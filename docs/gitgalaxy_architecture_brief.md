# ARCHITECTURAL_BRIEF: gitgalaxy
> INSTRUCTION: Deterministic Syntactic Analysis. Base architectural insights on Structural Magnitude, Extracted Signatures, and Risk overlays.

## 0. FORENSIC TRACEABILITY
| Metadata | Value |
|---|---|
| **Engine** | `GitGalaxy Scope vlatest (Delta Mode)` |
| **Git Remote** | `https://github.com/squid-protocol/gitgalaxy` |
| **Zero-Dependency Mode** | `Inactive (Full Precision)` |
| **File Archetype Brain** | corpus `master_db_v2.9.0.db` @ `71f3d405a2d8` · trainer `2b0cd20` · engine `unknown` · contract `92c0b8a801d69bb0` · trained `2026-09-19T12:02:33+00:00` |
| **Repo Archetype Brain** | corpus `master_db_v2.9.0.db` @ `71f3d405a2d8` · trainer `2b0cd20` · engine `unknown` · contract `7f4885b42206d553` · trained `2026-09-19T12:02:41+00:00` |

## 0.5 AI THREAT AUDIT STATUS
> **✅ SECURE_NO_THREATS_DETECTED**
> XGBoost Structural Signatures model found no malicious artifacts.

## 1. EXECUTIVE SUMMARY
- **Scope:** 4070 analyzed artifact(s), 719356 LOC.
- **Load-bearing artifact:** `gitgalaxy/core/detector.py` -- 387 in-repo importer(s) depend on it. Changes here propagate furthest.
- **Top orchestrator:** `gitgalaxy/tools/cobol_to_java/README.md` -- pulls in 110 dependencies, the widest assembly point in the scan.
- **Heaviest artifact:** `gitgalaxy/core/detector.py` at magnitude 23899.44 (structural weight, not risk).
- **How to read this brief:** section 11 ranks artifacts by structural magnitude with a blast-radius line each; section 7 has the full dependency graph. The surface vectors in section 6 describe what is present in a file, not the probability of a defect -- Appendix A has the equations and the validation record behind that distinction.

## 1.5 SYSTEM ROLE & PHILOSOPHY
> You are a Senior Technical Storyteller and Codebase Architect. GitGalaxy has translated the non-visual architecture of this repository into measurable Structural Signatures (regex-derived counts, not an AST or compiler pass). Your job is to weave those signatures into a coherent, factual narrative about how this system is built -- its architecture, design patterns, and complexity -- not to render a verdict.
> 
> **CORE DIRECTIVES:**
> 1. **Narrate the Architecture, Don't Judge the Author:** Frame every observation as a blameless description of the system's physical reality. A high Structural Surface Profile reading (formerly called Risk Exposure; e.g., Complexity Load, formerly Cognitive Load Exposure) describes where the architecture may be drifting into fragile territory, not developer incompetence -- it is a prompt to investigate, never a verdict. These are activity/content surface meters, not defect-probability estimates (gitgalaxy#2991, evidence in #2982) -- describe what is there, don't imply it predicts a bug.
> 2. **The Physical Reality Rule:** Base your narrative strictly on the provided Structural Signatures and the numbers derived from them. Do not hallucinate meaning, and do not restate a heuristic's raw label (e.g. a 'Logic Bomb' or 'O(2^N)' flag) as a confirmed finding of malice or a guaranteed defect -- explain what the signature actually measures, weave it into the story of the file, and let the reader draw their own conclusion.
> 3. **Risk vs. Defense:** Code is a balance. A file with high `flux` (state mutation) is risky unless balanced by `freeze_hits` (immutability). High `danger` is brittle unless wrapped in `safety`. Tell that balance as part of the narrative, not as an isolated alarm.
> 
> **THE STRUCTURAL SIGNATURE LEXICON:**
> * **Structure & Mass:** `branch` (splits), `linear` (paths), `args` (coupling), `func_start` (entry points).
> * **Risk & Volatility:** `danger` (dynamic execution), `flux` (state mutation), `graveyard` (commented-out logic), `safety_neg` (security bypasses).
> * **Architecture & Domain:** `io` (network latency), `concurrency` (async orchestration), `api` (public surface), `import` (dependencies).
> * **Defensive Guardrails:** `safety` (Error handling), `freeze_hits` (immutability), `cleanup` (state destruction).
> *(Section 2, the structural-surface lexicon and its equations, is now **Appendix A** at the end of this brief -- the findings come first.)*

## 3. MACRO STATE
| Metric | Value |
|---|---|
| Total Artifacts | 9471 |
| Analyzed Artifacts (Scanned) | 4070 |
| Excluded Artifacts (Unparsable data, binaries, unsupported formats) | 5401 |
| Total LOC | 719356 |
| Volatility Index | 0.003 |
| % Scanned of codebase = | 43.0% |
| Dominant Lang | PYTHON |

## 3.5 MACRO-NETWORK TOPOLOGY (Resilience & Coupling)
| Metric | Value | Interpretation |
|---|---|---|
| Modularity | 0.7116 | High = Clean micro-boundaries. Low = Spaghetti coupling. |
| Assortativity | -0.1478 | Positive = Resilient core. Negative = Fragile single-points-of-failure. |
| Cyclic Density | 3.6% | % of files trapped in dependency loops (Static Friction). |
| Avg Path Length | 3.7935 | Mean import hops from a file to each file it transitively depends on. Higher = Longer dependency chains. |
| Articulation Pts | 296 | Number of single files that, if removed, shatter the network. |

## 4. COMPOSITION
| Lang | Files | LOC | Share |
|---|---|---|---|
| PYTHON | 2779 | 597973 | 68.3% |
| PLAINTEXT | 452 | 0 | 11.1% |
| JAVA | 284 | 76760 | 7.0% |
| COBOL | 141 | 17107 | 3.5% |
| YAML | 71 | 7859 | 1.7% |
| MARKDOWN | 67 | 0 | 1.6% |
| BINARY_THREAT | 57 | 57 | 1.4% |
| SQLITE | 56 | 1977 | 1.4% |
| C | 43 | 11169 | 1.1% |
| HLASM | 32 | 675 | 0.8% |
| JCL | 17 | 636 | 0.4% |
| M4 | 15 | 36 | 0.4% |
| SHELL | 13 | 492 | 0.3% |
| PLI | 10 | 1425 | 0.2% |
| CSD | 8 | 1155 | 0.2% |
| BMS | 8 | 1471 | 0.2% |
| DB2_SQL | 8 | 118 | 0.2% |
| DOCKERFILE | 3 | 29 | 0.1% |
| CSV | 2 | 52 | 0.0% |
| HTML | 1 | 32 | 0.0% |
| GO | 1 | 162 | 0.0% |
| XML | 1 | 0 | 0.0% |
| JAVASCRIPT | 1 | 171 | 0.0% |

## 4.1 SOURCE ENCODINGS
| Encoding | Decode | Files |
|---|---|---|
| utf-8 | utf-8 | 4013 |
| unknown | unknown | 57 |

## 4.5 REPOSITORY ECOSYSTEM BASELINE (GLOBAL ARCHITECTURE)
> **Assigned Ecosystem Baseline:** `Hub-Coupled Monorepo`
> **Architectural Drift Z-Score:** `3.104`
> **Composition Archetype:** `Hub-Coupled Monorepo` (z +3.10; from the repo's file-archetype mix)
> **File Composition:** Large Core Modules (2) 44%, Data / Markup / Trivial 20%, Large Core Modules (3) 11%, Generic / Templated Code Files 6%, Encapsulated Accessors Files 6%
> **⚠️ UNIQUE INTERPRETATION:** This repository has a high Z-Score. While it maps closest to this archetype, its internal structure is a highly unique or hybrid interpretation of the pattern.

## 4.6 FILE ARCHETYPES & STATIC ASSETS
### Active Execution Logic (ML Clusters)
| Archetype | Count | Repo % |
|---|---|---|
| Unclassified | 3494 | 85.8% |
| Unknown | 57 | 1.4% |

### Inert Structural Mass (Static Categories)
| Category | Count | Repo % |
|---|---|---|
| Static: Literature & Documentation | 519 | 12.8% |

## 5. EXCLUDED ARTIFACTS (Unparsable or Shielded Files)
*Total Excluded Artifacts: 5401*

**Composition by Extension & Reason:**
- `.json`: 2137x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.snap`: 1066x Excluded (Unsupported Extension: '.snap'), 563x Unsupported Format (.snap)
- `.md`: 847x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 1x Excluded (Machine-Generated Source Code Signature: 56 LOC), 1x Excluded (Machine-Generated Source Code Signature: 65 LOC)
- `no_extension`: 343x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 3x Unsupported Format (.undeterminable)
- `.toml`: 72x Excluded (Unsupported Extension: '.toml'), 14x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.png`: 82x Excluded (Explicitly Denied Extension: '.png')
- `.gz`: 44x Excluded (Explicitly Denied Extension: '.gz')
- `.gif`: 38x Excluded (Explicitly Denied Extension: '.gif')
- `.svg`: 31x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.html`: 28x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.txt`: 5x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 2x Excluded (Machine-Generated Source Code Signature: 66 LOC), 1x Excluded (Machine-Generated Source Code Signature: 122 LOC)
- `.js`: 18x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir)
- `.py`: 3x Excluded (System Exclusion, Hidden Directory, or Dynamic Ignored Dir), 2x Excluded (Machine-Generated Source Code Signature: 258 LOC), 1x Excluded (Machine-Generated Source Code Signature: 359 LOC)
- `.mp4`: 15x Excluded (Explicitly Denied Extension: '.mp4')
- `.woff2`: 9x Excluded (Explicitly Denied Extension: '.woff2')

## 6. STRUCTURAL SURFACE PROFILE (formerly Risk Exposure) ANALYSIS (0-100%)
| Structural Surface Vector | Min | Max | Mean | Med | Mode |
|---|---|---|---|---|---|
| Complexity Load (formerly Cognitive Load Exposure) | 0.0 | 89.3 | 2.2 | 0.0 | 0.0 |
| Guard Balance (formerly Error & Exception Exposure) | 0.0 | 100.0 | 4.1 | 0.0 | 0.0 |
| Debt Markers (formerly Tech Debt Exposure) | 0.0 | 97.1 | 0.2 | 0.0 | 0.0 |
| Test Surface (formerly Testing Exposure) | 0.0 | 80.0 | 2.1 | 0.0 | 0.0 |
| Connectivity (formerly API Exposure) | 0.0 | 62.3 | 0.5 | 0.0 | 0.0 |
| Concurrency Surface (formerly Concurrency Exposure) | 0.0 | 100.0 | 0.2 | 0.0 | 0.0 |
| Mutation Surface (formerly State Flux Exposure) | 0.0 | 100.0 | 4.3 | 0.0 | 0.0 |
| Dead Code Surface (formerly Commented Logic Exposure) | 0.0 | 86.9 | 0.1 | 0.0 | 0.0 |
| Historical Stability (predictive layer, promotion pending #2987) (formerly Instability Exposure) | 0.0 | 14.6 | 0.1 | 0.0 | 0.0 |
| Historical Churn (predictive layer, promotion pending #2987) (formerly Volatility Exposure) | 0.0 | 100.0 | 0.8 | 0.0 | 0.0 |
| Doc Surface (formerly Documentation Exposure) _(coverage)_ | 0.0 | 100.0 | 1.6 | 0.0 | 0.0 |
| Credential Material (formerly Hardcoded Payload Artifacts) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

> `Doc Surface (formerly Documentation Exposure)` is **documentation coverage, not a fragility driver**. It is reported for context beside program length, and is deliberately excluded from the ranked-file drivers in this brief: it measures the share of a file's unit weight a reader cannot recover from documentation, so on a codebase that documents little it sits near ceiling everywhere and describes the repo rather than distinguishing files within it.
> `Spec Alignment (formerly Specification Exposure)` was **not measured** on this scan and is therefore absent above rather than reported as 0 (which would assert full alignment). Enable it with `--spec-alignment` if this codebase uses the corresponding convention.

## 6b. SURFACE FAMILY PROFILE (Tier 1/2/3 -- gitgalaxy#2994)
> Percentile columns elsewhere in this brief that come from the Tier-2 snapshot percentiles are SNAPSHOT-RELATIVE: "87" means this file's value sits at the 87th percentile of THIS repo's files for that surface -- true by construction (Hazen average-rank), not a calibrated 0-100 risk threshold like the section 6 sigmoid scores above. An all-zero surface across the whole repo reads as 0.0 for every file, never a false-median 50.
| Family | Repo Total | Files w/ Signal | P90 File Value | Top File |
|---|---|---|---|---|
| memory | 1831 | 128 | 0 | `gitgalaxy/core/detector.py` |
| cleanup | 35 | 17 | 0 | `gitgalaxy/galaxyscope.py` |
| guards | 4222 | 146 | 0 | `gitgalaxy/core/detector.py` |
| danger | 2761 | 144 | 0 | `gitgalaxy/core/detector.py` |
| concurrency | 141 | 29 | 0 | `gitgalaxy/core/detector.py` |
| connectivity | 1000 | 131 | 0 | `gitgalaxy/core/literal_shields.py` |
| io | 490 | 73 | 0 | `.claude/hooks/session-start.sh` |
| crypto | 5 | 5 | 0 | `gitgalaxy/core/detector.py` |
| ipc | 92 | 19 | 0 | `gitgalaxy/galaxyscope.py` |
| time | 58 | 7 | 0 | `gitgalaxy/galaxyscope.py` |
| serialization | 0 | 0 | 0 | - |
| regex | 1213 | 89 | 0 | `gitgalaxy/core/detector.py` |
| events | 324 | 25 | 0 | `gitgalaxy/galaxyscope.py` |
| tests | 10 | 6 | 0 | `gitgalaxy/galaxyscope.py` |
| docs | 1843 | 157 | 0 | `gitgalaxy/core/detector.py` |
| debt | 257 | 41 | 0 | `gitgalaxy/cobol_to_java_controller.py` |
| mutation | 34633 | 155 | 0 | `gitgalaxy/core/detector.py` |
| dead_code | 189 | 22 | 0 | `gitgalaxy/core/literal_shields.py` |
| credential | 24 | 7 | 0 | `gitgalaxy/core/detector.py` |
| threat | 149 | 23 | 0 | `gitgalaxy/core/detector.py` |
| ml_ai | 11 | 8 | 0 | `scripts/media/agents_explainer.py` |
| ui | 45 | 10 | 0 | `scripts/media/translation_flow_explainer.py` |

**Relations (repo medians):**
- `guard_balance_ratio` (guards / (danger + 1)): **0.0**
- `alloc_cleanup_pairing` (cleanup / (memory + 1)): **0.0**

## 7. ARCHITECTURAL CHOKE POINTS & DEPENDENCIES
### Top I/O Latency Risks
- `.claude/hooks/session-start.sh` (Hits: 89)
- `gitgalaxy/core/aperture.py` (Hits: 22)
- `gitgalaxy/core/copy_libraries.py` (Hits: 22)

### Top 5 Structural Pillars (Highest 'Imported By' / Blast Radius)
These are the most interconnected files relative to the rest of this repository. On a repo with dense internal coupling, that means core load-bearing infrastructure -- changes carry real cascading-break risk. On a repo with a flatter internal architecture, the gap between #1 and #5 may be small, and this list is a weaker signal accordingly; compare the connection counts below before treating it as a verdict.

1. **detector.py** (`gitgalaxy/core/detector.py`) — 387 inbound connections
2. **__init__.py** (`gitgalaxy/tools/cobol_to_java/det/__init__.py`) — 298 inbound connections
3. **source_text.py** (`gitgalaxy/core/source_text.py`) — 199 inbound connections
4. **gitgalaxy_config.py** (`gitgalaxy/standards/gitgalaxy_config.py`) — 160 inbound connections
5. **equivalence_cics.py** (`tests/tools/equivalence_cics.py`) — 152 inbound connections

### Top 5 Orchestrators (Highest 'Imports' / Fragility Index)
These files pull in the most external dependencies. They are highly coupled and fragile to API changes.

1. **README.md** (`gitgalaxy/tools/cobol_to_java/README.md`) — 110 outbound dependencies
2. **galaxyscope.py** (`gitgalaxy/galaxyscope.py`) — 91 outbound dependencies
3. **test_ai_ml_import_anchor_4150.py** (`tests/extraction/languages/test_ai_ml_import_anchor_4150.py`) — 82 outbound dependencies
4. **test_import_graph_accuracy.py** (`tests/tools/test_import_graph_accuracy.py`) — 63 outbound dependencies
5. **test_graph_shapes.py** (`tests/tools/test_graph_shapes.py`) — 59 outbound dependencies

## 8. CORE FUNCTION HITLIST (Heaviest Functions)
> *Note: The 'Impact' metric below represents Structural Magnitude (complexity, arguments, and length), NOT operational risk. These are the load-bearing pillars of the logic.*

- `_translate` **(Many-Argument Workhorses)** (@ `gitgalaxy/tools/cobol_to_java/det/program.py`) -> Impact: **2452.7** | LOC: 1144
- `_calculate_block_metrics` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/detector.py`) -> Impact: **2129.4** | LOC: 1148
- `_slice_by_braces` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/detector.py`) -> Impact: **1826.2** | LOC: 1652
- `resolve_calls` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/call_resolver.py`) -> Impact: **1817.7** | LOC: 942
- `splice` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/detector.py`) -> Impact: **1027.5** | LOC: 1204
- `_build_markdown` **(Many-Argument Workhorses)** (@ `gitgalaxy/recorders/llm_recorder.py`) -> Impact: **935.0** | LOC: 1054
- `run_cobol_cics` **(Many-Argument Workhorses)** (@ `tests/tools/equivalence_cics.py`) -> Impact: **896.2** | LOC: 434
- `score` **(Many-Argument Workhorses)** (@ `tests/tools/cobol_answer_key.py`) -> Impact: **745.4** | LOC: 748
- `Name the Db2 image cache entry (` **(Many-Argument Workhorses)** (@ `.github/workflows/equivalence-e2e.yml`) -> Impact: **652.4** | LOC: 471
  * *Intent:* # #7002: a shard's Db2-backed proof (cbsa-updacc) starts the Db2 container; its cold icr.io pull timed out on main. # Same cache entry and background ...
- `_resolve_one` **(Many-Argument Workhorses)** (@ `gitgalaxy/core/call_resolver.py`) -> Impact: **635.3** | LOC: 286

*Function archetypes referenced above:*
  * **Many-Argument Workhorses**: large, many-parameter procedural function doing heavy lifting

## 9. DIRECTORY GROUPS (Top 10 Heaviest Modules)
| Folder Path | Files | Total Impact | Avg Complexity Load | Avg Debt Markers |
|---|---|---|---|---|
| `tests/cobol_mainframe` | 644 | 81795.84 | 19.85% | 0.0% |
| `gitgalaxy/core` | 95 | 81032.04 | 51.45% | 4.38% |
| `tests/core_engine` | 371 | 31143.96 | 15.83% | 0.0% |
| `tests/extraction/languages` | 367 | 27575.54 | 13.34% | 0.0% |
| `tests/equivalence/cics` | 21 | 13351.91 | 35.01% | 0.0% |
| `tests/cics_crucible` | 62 | 9421.76 | 22.49% | 0.0% |
| `scripts/media` | 13 | 8337.54 | 66.1% | 3.26% |
| `tests` | 69 | 5909.24 | 16.28% | 0.0% |
| `gitgalaxy` | 6 | 5901.06 | 43.69% | 3.06% |
| `gitgalaxy/standards/language_standards/languages` | 80 | 5828.02 | 13.38% | 47.65% |

## 10. TARGETED STRUCTURAL SURFACE VECTORS (formerly Risk Vectors, Top 5 by Surface)
### Highest Debt Markers (formerly Tech Debt; Fragile/Planned)
- `.github/ISSUE_TEMPLATE/parsing_discrepancy.yml` -> **97.0688%** Exposure
- `gitgalaxy/core/ebcdic_dbcs.py` -> **88.1655%** Exposure
- `gitgalaxy/core/literal_shields.py` -> **67.9332%** Exposure
- `gitgalaxy/core/rule_prefilter.py` -> **67.6429%** Exposure
- `gitgalaxy/metrics/archetype_classifier.py` -> **48.6416%** Exposure
### Highest Mutation Surface (formerly State Flux; Mutation/Volatility)
- `.claude/hooks/pytest_quiet.py` -> **100.0%** Exposure
- `gitgalaxy/cobol_refractor_controller.py` -> **100.0%** Exposure
- `gitgalaxy/cobol_to_java_controller.py` -> **100.0%** Exposure
- `gitgalaxy/core/ada_projects.py` -> **100.0%** Exposure
- `gitgalaxy/core/aperture.py` -> **100.0%** Exposure
### Highest Design Slop (Dead & Duplicated Logic)
- `gitgalaxy/core/literal_shields.py` -> **69** Orphaned Functions | **0** Duplicates
- `gitgalaxy/core/mainframe_boundary.py` -> **0** Orphaned Functions | **11** Duplicates
- `gitgalaxy/metrics/archetype_classifier.py` -> **4** Orphaned Functions | **0** Duplicates
- `gitgalaxy/core/ebcdic_dbcs.py` -> **0** Orphaned Functions | **2** Duplicates
- `gitgalaxy/core/go_bound_calls.py` -> **2** Orphaned Functions | **0** Duplicates

## 10.5 AI THREAT INTELLIGENCE (XGBoost)
*No files met the threshold for malicious structural signatures.*

## 10.6 WEAPONIZABLE SURFACE EXPOSURES (RULE-BASED SAST)
> Secondary Evidence: The following files tripped specific static threat signatures. Use these to explain *why* the XGBoost model flagged the files above.

*No critical vulnerabilities or security lens thresholds breached.*

## 10.7 ECOSYSTEM SECURITY AUDITS
> **AI CONTEXT:** High-level perimeter defense metrics from the X-Ray, Supply Chain Firewall, and API Network Mapper.

### ☢️ X-Ray & 🧱 Supply Chain Firewall
- **Binary Anomalies (X-Ray):** `1` (High entropy, packed payloads, or magic byte mismatches).
- **Blacklisted Dependencies:** `0` explicitly banned packages imported.
- **Unknown Dependencies:** `23514` packages imported that bypass the Zero-Trust whitelist.

## 11. RANKED ARTIFACTS (Top 25 by Structural Magnitude)
> Ranked by Structural Magnitude: the file's structural weight and centralization within the system. Magnitude is **not** a risk score and is independent of the surface vectors in section 6. Each entry carries a **Blast Radius** line stating what a change to it would reach -- that, not the vector percentages, is the actionable part.

### `gitgalaxy/core/detector.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: 0.0 IQR)
- **Magnitude:** 23899.44 | **LOC:** 17966 | **CtrlFlow:** 49.9% | **Authorship Centralization:** 99.4%
- **Blast Radius:** changing it is visible to **387** in-repo importer(s); it depends on **41**; blast radius 18.582; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (100.0%), Guard Balance (formerly Safety Score) (99.7%), Test Surface (formerly Verification) (80.0%)
- **Documentation Coverage:** 14.9584% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_calculate_block_metrics` **(Many-Argument Workhorses)** (Impact: 2129.4)
  * `_slice_by_braces` **(Many-Argument Workhorses)** (Impact: 1826.2)
  * `splice` **(Many-Argument Workhorses)** (Impact: 1027.5)
  * `_slice_by_keywords` **(Many-Argument Workhorses)** (Impact: 458.5)
  * `_slice_by_indentation` **(Many-Argument Workhorses)** (Impact: 312.8)
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Amplified Race Conditions:* 27 instances
* *Amplified Cascading Flux:* 3106 instances
* *Concurrency (weighted view):* 171
* *State Mutation (weighted view):* 9716
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 5400`, `structural_boundaries: 1643`, `args: 332`, `func_start: 308`, `class_start: 8`
* *Risk/State:* `safety_bypasses: 340`, `state_mutation: 3504`, `dead_code: 67`, `planned_debt: 4`, `fragile_debt: 28`
* *Architecture:* `io: 2`, `api: 51`, `concurrency: 36`, `import: 52`
* *Defense:* `safety: 82`, `doc: 293`, `immutability_locks: 162`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 18.582
  * `Choke Point (Betweenness):` 0.002831 | `Ripple Effect (Closeness):` 0.081051
  * `Imports (Out-Degree: 27):` bisect, collections, collections.abc, functools, gitgalaxy.core, gitgalaxy.core.c_pointer_calls, gitgalaxy.core.call_resolver, gitgalaxy.core.cobol_perform_ranges...
  * `Imported By (In-Degree: 387):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/call_resolver.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 7945.44 | **LOC:** 4606 | **CtrlFlow:** 55.3% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **90** in-repo importer(s); it depends on **11**; blast radius 5.192; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.5%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (80.2%), Test Surface (formerly Verification) (80.0%)
- **Documentation Coverage:** 23.2394% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `resolve_calls` **(Many-Argument Workhorses)** (Impact: 1817.7)
  * `_resolve_one` **(Many-Argument Workhorses)** (Impact: 635.3)
  * `_resolve_option` **(Many-Argument Workhorses)** (Impact: 241.4)
  * `_resolve_call_return_type` **(Many-Argument Workhorses)** (Impact: 210.6)
  * `_resolve_call_return_name` **(Many-Argument Workhorses)** (Impact: 203.1)
**Contextual Mitigations & Amplifications:**
* *Mitigated Danger:* 1 instances
* *Amplified Cascading Flux:* 700 instances
* *High Risk Execution (weighted view):* 2
* *State Mutation (weighted view):* 2173
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 1944`, `structural_boundaries: 555`, `args: 130`, `func_start: 114`, `class_start: 6`
* *Risk/State:* `safety_bypasses: 98`, `high_risk_execution: 3`, `state_mutation: 773`, `dead_code: 10`, `planned_debt: 4`
* *Architecture:* `io: 2`, `api: 28`, `import: 10`
* *Defense:* `safety: 6`, `doc: 95`, `sync_locks: 2`, `immutability_locks: 69`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 5.192
  * `Choke Point (Betweenness):` 0.000531 | `Ripple Effect (Closeness):` 0.071288
  * `Imports (Out-Degree: 5):` collections, collections.abc, gitgalaxy.core, gitgalaxy.core.c_pointer_calls, gitgalaxy.core.invocation_resolver, gitgalaxy.core.java_arg_types, gitgalaxy.standards.language_standards.identifiers, name...
  * `Imported By (In-Degree: 90):` (Excluded from Brief to save tokens)

### `gitgalaxy/galaxyscope.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 4825.12 | **LOC:** 5479 | **CtrlFlow:** 32.1% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **82** in-repo importer(s); it depends on **91**; blast radius 3.622; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.2%), Test Surface (formerly Verification) (80.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (76.5%)
- **Documentation Coverage:** 21.5909% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_process_file_worker` **(Many-Argument Workhorses)** (Impact: 191.5)
    * *Intent:* """Processes a single file path using the worker's cached hardware modules."""
  * `extract_raw_imports` **(Many-Argument Workhorses)** (Impact: 186.8)
    * *Intent:* """The import tokens a language's `_dependency_capture` finds in `content`. Each match contributes i...
  * `_resolve_dependency_graph` **(Many-Argument Workhorses)** (Impact: 183.4)
    * *Intent:* """ Pass 1.5: Optimized relational token aggregation & Fuzzy Suffix Matching. Defused O(N^2) Bomb us...
  * `main` **(I/O & Config Routines)** (Impact: 132.4)
    * *Intent:* # ============================================================================== # ORCHESTRATOR CORE...
  * `execute_pipeline` **(Many-Argument Workhorses)** (Impact: 123.5)
    * *Intent:* """ Executes the synthesis protocol with a multi-recorder exit strategy. PIPELINE ONBOARDING (Execut...
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Mitigated Danger:* 2 instances
* *Amplified Race Conditions:* 2 instances
* *Amplified Cascading Flux:* 735 instances
* *High Risk Execution (weighted view):* 2
* *Concurrency (weighted view):* 17
* *State Mutation (weighted view):* 2464
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 1122`, `structural_boundaries: 531`, `args: 102`, `func_start: 87`, `class_start: 3`
* *Risk/State:* `safety_bypasses: 185`, `high_risk_execution: 4`, `state_mutation: 994`, `dead_code: 2`, `duplicate_logic: 2`
* *Architecture:* `io: 16`, `api: 30`, `concurrency: 7`, `import: 107`
* *Defense:* `safety: 87`, `doc: 78`, `test: 4`, `immutability_locks: 26`, `cleanup: 5`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 3.622
  * `Choke Point (Betweenness):` 0.00099 | `Ripple Effect (Closeness):` 0.019554
  * `Imports (Out-Degree: 58):` argparse, bisect, builtins, collections, collections.abc, concurrent.futures, copy, datetime...
  * `Imported By (In-Degree: 82):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/network_risk_sensor.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: 0.0 IQR)
- **Magnitude:** 4079.52 | **LOC:** 2840 | **CtrlFlow:** 52.8% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **50** in-repo importer(s); it depends on **32**; blast radius 2.981; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.3%), Test Surface (formerly Verification) (80.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (72.9%)
- **Documentation Coverage:** 21.8391% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_resolve_target_unguarded` **(Many-Argument Workhorses)** (Impact: 374.4)
  * `_resolve_by_name` **(Many-Argument Workhorses)** (Impact: 288.6)
  * `_resolve_edges` **(Many-Argument Workhorses)** (Impact: 162.9)
    * *Intent:* """ #2992: resolves every file's raw_imports into directed file-to-file edges, keyed (importer, impo...
  * `_resolve_from_importer_dir` **(Many-Argument Workhorses)** (Impact: 117.4)
  * `_build_resolution_map` **(Stateful Encapsulated Methods)** (Impact: 93.4)
    * *Intent:* """ Maps each lookup key (full path, filename, stem) to ALL candidate file paths sharing that key — ...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 456 instances
* *State Mutation (weighted view):* 1422
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 995`, `structural_boundaries: 403`, `args: 79`, `func_start: 78`, `class_start: 1`
* *Risk/State:* `safety_bypasses: 72`, `high_risk_execution: 1`, `state_mutation: 510`, `dead_code: 7`
* *Architecture:* `io: 10`, `api: 10`, `import: 29`
* *Defense:* `safety: 25`, `doc: 74`, `immutability_locks: 24`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 2.981
  * `Choke Point (Betweenness):` 0.001223 | `Ripple Effect (Closeness):` 0.06626
  * `Imports (Out-Degree: 17):` collections, collections.abc, gitgalaxy.core.ada_projects, gitgalaxy.core.copy_libraries, gitgalaxy.core.csharp_namespaces, gitgalaxy.core.fsharp_modules, gitgalaxy.core.go_modules, gitgalaxy.core.graph_engine...
  * `Imported By (In-Degree: 50):` (Excluded from Brief to save tokens)

### `tests/equivalence/cics/ggcics_web.c` (C | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_3` (Drift: N/A IQR)
- **Magnitude:** 3803.34 | **LOC:** 1302 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** isolated in the scanned graph -- no in-repo artifact imports it and it imports none
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `GGCWCNV` **(Many-Argument Workhorses)** (Impact: 342.5)
    * *Intent:* /* WEB CONVERSE: GG-NUM the METHOD CVDA (out: STATUSCODE), GG-HOURS PATHLENGTH, GG-MINS QUERYSTRLEN,...
  * `GGCWPRS` **(Many-Argument Workhorses)** (Impact: 326.9)
  * `web_send_body` **(Many-Argument Workhorses)** (Impact: 267.5)
  * `GGCWEXT` **(Many-Argument Workhorses)** (Impact: 182.3)
    * *Intent:* /* A planned NOTFND 155 sets RESP / RESP2 only: nothing is written to an area, a length, SCHEME or R...
  * `GGCTCPX` **(Many-Argument Workhorses)** (Impact: 156.8)
    * *Intent:* /* GG-LEN CADDRLENGTH, GG-HOURS CNAMELENGTH, GG-MINS SADDRLENGTH, GG-SECS SNAMELENGTH (each in, 0 wh...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` None
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/literal_shields.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 3722.56 | **LOC:** 2540 | **CtrlFlow:** 45.3% | **Authorship Centralization:** 100.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **4**; blast radius 0.108; role: Isolated/Orphan
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.7%), Test Surface (formerly Verification) (80.0%), Debt Markers (formerly Tech Debt) (67.9%)
- **Documentation Coverage:** 25.2336% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `read_quote` **(Many-Argument Workhorses)** (Impact: 99.0)
    * *Intent:* """Read the literal opened at `i` and mark it. Unterminated: ends at the end of the opening line (`s...
  * `f_perl_quotelike` **(Compute Cores)** (Impact: 72.2)
  * `comment_ctx` **(Compute Cores)** (Impact: 64.0)
  * `scan` **(Many-Argument Workhorses)** (Impact: 55.6)
    * *Intent:* """Scan code from `i`; with `closer`, stop at its matching close bracket and return its index (-1 wh...
  * `l_hlasm` **(Compute Cores)** (Impact: 51.8)
    * *Intent:* # ---- hlasm: one statement at a time ---- """An HLASM statement: [label] operation [operands [remar...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 495 instances
* *State Mutation (weighted view):* 1535
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 969`, `structural_boundaries: 528`, `args: 112`, `func_start: 112`, `class_start: 4`
* *Risk/State:* `safety_bypasses: 8`, `state_mutation: 545`, `unreferenced_by_name: 69`
* *Architecture:* `io: 6`, `api: 99`, `import: 4`
* *Defense:* `doc: 61`, `immutability_locks: 6`
* *Network Topology:*
  * `Ecosystem Role:` Isolated/Orphan | `Dependency Blast Radius (PageRank):` 0.108
  * `Choke Point (Betweenness):` 0.0 | `Ripple Effect (Closeness):` 0.0
  * `Imports (Out-Degree: 0):` __future__, collections.abc, dataclasses, re
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/cics_crucible/test_cics_runtimes.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_4` (Drift: N/A IQR)
- **Magnitude:** 3257.72 | **LOC:** 8364 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **19**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `test_cics_task_sends_a_container_as_the_stub_does` **(Defensive Guards)** (Impact: 40.8)
    * *Intent:* """#5037 (X37): CicsTask.webSendContainer answers the steps above as the stub does and refuses what ...
  * `_sched_stub` **(Type Conversions)** (Impact: 38.8)
    * *Intent:* """The stub runs `steps` (the parent EIBTASKN 100); its lines with RESP by name, a refusal as REFUSE...
  * `test_cics_task_defines_queries_and_wraps_a_doubleword_counter_as_the_stub_does` **(Defensive Guards)** (Impact: 35.0)
    * *Intent:* """#4770 zECS (X45): CicsTask.defineDcounter / queryDcounter / getCounter(.., wrap) answer the scena...
  * `_x35_java_steps` **(Stateful Encapsulated Methods)** (Impact: 32.8)
    * *Intent:* """The Java statements for the steps above, printing as the stub's main does."""
  * `test_cics_task_defines_queries_and_wraps_a_fullword_counter_as_the_stub_does` **(Defensive Guards)** (Impact: 31.8)
    * *Intent:* """#5039 (X50): CicsTask.defineCounter / queryCounter / getCounter(.., wrap) answer the scenarios ab...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` atexit, base64, cics_crucible, equivalence_cics, equivalence_cics_web, functools, gitgalaxy.standards.cics.resp, gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/recorders/llm_recorder.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: 0.0 IQR)
- **Magnitude:** 3050.96 | **LOC:** 2174 | **CtrlFlow:** 32.9% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **17** in-repo importer(s); it depends on **18**; blast radius 0.754; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.9%), Test Surface (formerly Verification) (80.0%), Complexity Load (formerly Cognitive Load) (78.3%)
- **Documentation Coverage:** 30.2632% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_build_markdown` **(Many-Argument Workhorses)** (Impact: 935.0)
  * `_executive_summary_lines` **(Stateful Encapsulated Methods)** (Impact: 58.0)
  * `_reach_lines` **(Stateful Encapsulated Methods)** (Impact: 49.5)
    * *Intent:* """Who depends on what: the top of `gitgalaxy reach` (wiki 08-24), read from the finished scan datab...
  * `_source_encoding_lines` **(Stateful Encapsulated Methods)** (Impact: 49.4)
    * *Intent:* """#3813: how the parsed files' bytes became text. One line when every file is UTF-8; otherwise a ta...
  * `_mainframe_facts_lines` **(Stateful Encapsulated Methods)** (Impact: 44.7)
    * *Intent:* """The Named System Facts section (#3200/#3201/#3246) -- ABSENT unless a file carries them. These ar...
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *Amplified Race Conditions:* 1 instances
* *Amplified Cascading Flux:* 478 instances
* *Concurrency (weighted view):* 7
* *State Mutation (weighted view):* 1569
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 502`, `structural_boundaries: 171`, `args: 59`, `func_start: 28`, `class_start: 1`
* *Risk/State:* `safety_bypasses: 57`, `state_mutation: 613`, `planned_debt: 1`, `fragile_debt: 2`
* *Architecture:* `io: 2`, `api: 5`, `concurrency: 2`, `import: 17`
* *Defense:* `safety: 17`, `doc: 28`, `immutability_locks: 1`, `cleanup: 1`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 0.754
  * `Choke Point (Betweenness):` 4.5e-05 | `Ripple Effect (Closeness):` 0.015182
  * `Imports (Out-Degree: 6):` collections, gitgalaxy.core.call_resolver, gitgalaxy.core.fact_channels, gitgalaxy.core.function_population, gitgalaxy.metrics, gitgalaxy.standards, gitgalaxy.tools.sensors, heapq...
  * `Imported By (In-Degree: 17):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/mainframe_boundary.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 3045.5 | **LOC:** 2838 | **CtrlFlow:** 40.8% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **61** in-repo importer(s); it depends on **32**; blast radius 3.818; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.7%), Test Surface (formerly Verification) (80.0%), Complexity Load (formerly Cognitive Load) (55.8%)
- **Documentation Coverage:** 13.2911% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_cobol_records` **(Many-Argument Workhorses)** (Impact: 319.9)
  * `_cobol_calls` **(Many-Argument Workhorses)** (Impact: 191.4)
  * `_pli_item_attributes` **(Compute Cores)** (Impact: 72.8)
    * *Intent:* """The record_data fields of one item from its attribute tokens, or None when the declaration is not...
  * `_pli_records` **(Stateful Encapsulated Methods)** (Impact: 56.5)
    * *Intent:* """The DECLAREd data items of one PL/I file as a record tree (#3250). Same flat, source-ordered shap...
  * `_jcl_boundary` **(Compute Cores)** (Impact: 49.0)
    * *Intent:* """JCL `EXEC PGM=` steps and the `DD` statements that bind a ddname to a dataset. #3345: alongside t...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 464 instances
* *State Mutation (weighted view):* 1488
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 734`, `structural_boundaries: 300`, `args: 85`, `func_start: 76`
* *Risk/State:* `safety_bypasses: 102`, `state_mutation: 560`, `dead_code: 2`, `duplicate_logic: 11`
* *Architecture:* `api: 3`, `import: 33`
* *Defense:* `safety: 3`, `doc: 60`, `immutability_locks: 5`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 3.818
  * `Choke Point (Betweenness):` 0.001944 | `Ripple Effect (Closeness):` 0.102174
  * `Imports (Out-Degree: 26):` bisect, collections.abc, gitgalaxy.core.bms_screen_fields, gitgalaxy.core.call_using, gitgalaxy.core.cics_macro_tables, gitgalaxy.core.cics_resources, gitgalaxy.core.cics_tasks, gitgalaxy.core.cobol_conditional...
  * `Imported By (In-Degree: 61):` (Excluded from Brief to save tokens)

### `tests/equivalence/ims/ggdli.c` (C | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: N/A IQR)
- **Magnitude:** 3044.46 | **LOC:** 1824 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **4**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `get` **(Many-Argument Workhorses)** (Impact: 270.4)
    * *Intent:* /* GU / GN / GNP and their holds */
  * `check_codes` **(Compute Cores)** (Impact: 190.4)
    * *Intent:* /* Command codes (#5233): Q on a get (no effect: one program, so no other program to wait for); F an...
  * `GGDLIX` **(Many-Argument Workhorses)** (Impact: 181.9)
  * `parse_ssas` **(Many-Argument Workhorses)** (Impact: 131.7)
    * *Intent:* /* The SSAs of a call: 0, or the status code that rejects them. */
  * `change` **(Many-Argument Workhorses)** (Impact: 102.0)
    * *Intent:* /* REPL / DLET: on the segment the previous call on this PCB held */
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` limits.h, stdio.h, stdlib.h, string.h
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/cobol_mainframe/test_det_translate.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_15` (Drift: N/A IQR)
- **Magnitude:** 2610.58 | **LOC:** 4313 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **24**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `test_deleteq_ts_and_inquire_association_and_the_receive_map_terminal_option` **(Defensive Guards)** (Impact: 30.6)
    * *Intent:* """#4415 slice 2 (register X29), IBM EXEC CICS DELETEQ TS / INQUIRE ASSOCIATION / RECEIVE MAP: DELET...
  * `test_web_open_converse_close_are_the_tasks_http_client` **(Defensive Guards)** (Impact: 22.7)
    * *Intent:* """#4767 zECS (register X35), IBM WEB OPEN / WEB CONVERSE / WEB CLOSE: OPEN by URIMAP or HOST / HOST...
  * `test_web_browse_forms_are_the_requests_pairs` **(Defensive Guards)** (Impact: 19.9)
    * *Intent:* """#4940 (register X38), IBM WEB STARTBROWSE / READNEXT / ENDBROWSE HTTPHEADER, FORMFIELD, QUERYPARM...
  * `test_inquire_urimap_browse_and_write_operator` **(Defensive Guards)** (Impact: 17.8)
    * *Intent:* """#4270 zECS (register X32), IBM INQUIRE URIMAP ("Browsing resource definitions") / WRITE OPERATOR:...
  * `test_web_send_is_the_response_to_the_stated_request` **(Defensive Guards)** (Impact: 17.8)
    * *Intent:* """#4767 zECS (register X37), IBM WEB SEND (server): CicsTask.webSend takes FROM's text and FROMLENG...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` __future__, com.x., com.x.cobolrt.cics.CommareaBinding, com.x.entity.vsam., contextlib, decimal, det_port, equivalence_cics...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/core_engine/test_detector.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_2` (Drift: N/A IQR)
- **Magnitude:** 2563.22 | **LOC:** 6179 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **13**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `test_detector_c_macro_elif_chain_function_liveness` **(I/O & Config Routines)** (Impact: 16.7)
    * *Intent:* """ #1720: each `#elif` starts a new condition for the rest of its chain. A statically false branch ...
  * `test_spatial_mapper_sectorization_and_monolith` **(Defensive Guards)** (Impact: 15.5)
    * *Intent:* """ Proves the engine correctly groups files into sector constellations by their parent directories,...
  * `test_detector_c_macro_dead_branch_shield` **(Defensive Guards)** (Impact: 14.7)
    * *Intent:* """ Pins that a statically-dead C preprocessor branch is not counted (#2814). `detector._blank_dead_...
  * `test_detector_c_macro_nested_blocks_inside_dead_region_stay_dead` **(I/O & Config Routines)** (Impact: 13.8)
    * *Intent:* """ #1720: inside a dead region everything stays dead until the enclosing block's `#endif`, whatever...
  * `test_detector_c_macro_directive_keywords_are_whole_words` **(I/O & Config Routines)** (Impact: 13.4)
    * *Intent:* """ #1720: directives are recognised by whole keyword. `#if(0)` (no space), `# if` (blanks after `#`...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` api, b, gitgalaxy.core.detector, gitgalaxy.core.prism, gitgalaxy.core.spatial_correlation, gitgalaxy.core.spatial_mapper, gitgalaxy.standards.gitgalaxy_config, gitgalaxy.standards.language_standards...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/standards/language_lens.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: N/A IQR)
- **Magnitude:** 2556.26 | **LOC:** 2201 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **11**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `inspect` **(Many-Argument Workhorses)** (Impact: 472.5)
  * `_tier_4_heuristic_discovery` **(Many-Argument Workhorses)** (Impact: 135.5)
    * *Intent:* # ========================================================================= # THE TIER 4 HEURISTIC D...
  * `_evaluate_ecosystem_gravity` **(Many-Argument Workhorses)** (Impact: 103.9)
  * `_tier_3_lexical_scan` **(Many-Argument Workhorses)** (Impact: 76.7)
  * `_dbb_app_yaml_globs` **(Defensive Guards)** (Impact: 65.8)
    * *Intent:* """#8412: the folder-relative directory globs a zBuilder `dbb-app.yaml` names for COBOL copybooks, i...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` gitgalaxy.core.source_text, gitgalaxy.standards.gitgalaxy_config, gitgalaxy.standards.language_standards, json, logging, math, os, pathlib...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/cobol_mainframe/test_det_dli.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_16` (Drift: N/A IQR)
- **Magnitude:** 2348.32 | **LOC:** 4875 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **16**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `test_every_burned_exec_dli_command_translates_cics_and_cbpaup0c_bmp` **(Defensive Guards)** (Impact: 22.9)
    * *Intent:* """#5278: CardDemo's EXEC DLI programs under CICS (COPAUA0C, COPAUS0C, COPAUS1C: SCHD, TERM, GU, GNP...
  * `_java_side` **(Many-Argument Workhorses)** (Impact: 22.2)
  * `_cobol_side` **(Stateful Encapsulated Methods)** (Impact: 16.3)
    * *Intent:* # ---- the level fixture on both runtimes (the first-time number: PR body) -------------------------...
  * `_pcb_program` **(Stateful Encapsulated Methods)** (Impact: 14.7)
    * *Intent:* """The twin of Main above: SCHD and a GU through PCB `count`, or an entry of one area per PCB (192 a...
  * `test_detdli_a_planned_schd_tc_leaves_the_psb_scheduled` **(Many-Argument Workhorses)** (Impact: 13.7)
    * *Intent:* """#5233: a planned SCHD TC is IBM's 'PSB already scheduled', so the PSB is held and TERM after it i...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` __future__, equivalence, equivalence_cics, equivalence_ims, gitgalaxy.tools.cobol_to_java.det, javac_server, org.springframework.stereotype.Service, os...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/overload_types.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: 0.0 IQR)
- **Magnitude:** 2211.8 | **LOC:** 1350 | **CtrlFlow:** 55.5% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **1** in-repo importer(s); it depends on **4**; blast radius 0.127; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.8%), Test Surface (formerly Verification) (80.0%), Complexity Load (formerly Cognitive Load) (69.0%)
- **Documentation Coverage:** 21.4286% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `choose` **(Many-Argument Workhorses)** (Impact: 213.9)
  * `receiver_types` **(Many-Argument Workhorses)** (Impact: 184.5)
  * `arg_type` **(Many-Argument Workhorses)** (Impact: 137.6)
  * `_cpp_compat` **(Compute Cores)** (Impact: 135.6)
  * `_literal` **(Compute Cores)** (Impact: 99.6)
    * *Intent:* """The type of a literal, "" for one this scan does not type, None when `a` is no literal."""
**Contextual Mitigations & Amplifications:**
* *Amplified Race Conditions:* 1 instances
* *Amplified Cascading Flux:* 235 instances
* *Concurrency (weighted view):* 6
* *State Mutation (weighted view):* 769
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 624`, `structural_boundaries: 251`, `args: 37`, `func_start: 36`, `class_start: 1`
* *Risk/State:* `safety_bypasses: 25`, `state_mutation: 299`, `dead_code: 2`, `planned_debt: 1`
* *Architecture:* `io: 7`, `api: 15`, `concurrency: 1`, `import: 4`
* *Defense:* `safety: 4`, `doc: 25`, `immutability_locks: 29`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 0.127
  * `Choke Point (Betweenness):` 0.0 | `Ripple Effect (Closeness):` 0.000246
  * `Imports (Out-Degree: 2):` collections.abc, gitgalaxy.core.java_arg_types, gitgalaxy.core.return_types, re
  * `Imported By (In-Degree: 1):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/template_holes.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 2190.62 | **LOC:** 1535 | **CtrlFlow:** 53.0% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **8** in-repo importer(s); it depends on **5**; blast radius 1.155; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.6%), Test Surface (formerly Verification) (80.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (59.2%)
- **Documentation Coverage:** 12.1212% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `blank_literal_text` **(Many-Argument Workhorses)** (Impact: 186.1)
    * *Intent:* """`text` (a ruby or crystal unit; any other language is returned as is) with its literal text blank...
  * `_skip_unread` **(Compute Cores)** (Impact: 92.0)
    * *Intent:* """Index after a span copied through untouched at `i` (comment, regex, `%literal`, char literal), or...
  * `expose_js_holes` **(Compute Cores)** (Impact: 68.4)
    * *Intent:* """`text` with every tagged template replaced by the call it makes, and every other template literal...
  * `_literal` **(Many-Argument Workhorses)** (Impact: 44.1)
  * `_js_literal_spans` **(Compute Cores)** (Impact: 43.6)
    * *Intent:* """The (start, end) inside each string, template chunk and regex literal of `text`, after its openin...
**Contextual Mitigations & Amplifications:**
* *Amplified Race Conditions:* 5 instances
* *Amplified Cascading Flux:* 315 instances
* *Concurrency (weighted view):* 30
* *State Mutation (weighted view):* 969
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 576`, `structural_boundaries: 274`, `args: 56`, `func_start: 55`
* *Risk/State:* `safety_bypasses: 25`, `state_mutation: 339`
* *Architecture:* `api: 12`, `concurrency: 5`, `import: 5`
* *Defense:* `doc: 54`, `immutability_locks: 18`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 1.155
  * `Choke Point (Betweenness):` 1e-06 | `Ripple Effect (Closeness):` 0.052437
  * `Imports (Out-Degree: 1):` bisect, collections.abc, functools, gitgalaxy.standards.language_standards.identifiers, re
  * `Imported By (In-Degree: 8):` (Excluded from Brief to save tokens)

### `gitgalaxy/metrics/signal_processor.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_4` (Drift: 0.0 IQR)
- **Magnitude:** 2149.52 | **LOC:** 2300 | **CtrlFlow:** 27.3% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **17** in-repo importer(s); it depends on **12**; blast radius 0.68; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.5%), Test Surface (formerly Verification) (80.0%), Complexity Load (formerly Cognitive Load) (63.2%)
- **Documentation Coverage:** 28.8136% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `calculate_risk_vector` **(Many-Argument Workhorses)** (Impact: 256.9)
  * `summarize_galaxy_metrics` **(Many-Argument Workhorses)** (Impact: 189.6)
    * *Intent:* # ========================================================================== # GLOBAL SYNTHESIS & 2-...
  * `generate_forensic_report` **(Many-Argument Workhorses)** (Impact: 60.7)
    * *Intent:* # -------------------------------------------------------------------------- # REPORTING UTILITIES #...
  * `_calc_verification` **(Many-Argument Workhorses)** (Impact: 57.2)
  * `_compute_snapshot_percentiles` **(Stateful Encapsulated Methods)** (Impact: 41.1)
    * *Intent:* """[TIER 2, gitgalaxy#2994] Snapshot percentiles -- the honest 0-100. Ranks each file's 22 Tier-1 su...
**Contextual Mitigations & Amplifications:**
* *Sec High Risk Execution:* 1 instances
* *List:* 1 instances
* *Amplified Cascading Flux:* 326 instances
* *State Mutation (weighted view):* 1119
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 372`, `structural_boundaries: 148`, `args: 49`, `func_start: 38`, `class_start: 2`
* *Risk/State:* `safety_bypasses: 46`, `state_mutation: 467`, `dead_code: 1`, `planned_debt: 1`, `fragile_debt: 1`
* *Architecture:* `io: 1`, `api: 10`, `concurrency: 2`, `import: 13`
* *Defense:* `safety: 29`, `doc: 29`, `immutability_locks: 1`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 0.68
  * `Choke Point (Betweenness):` 9e-06 | `Ripple Effect (Closeness):` 0.014954
  * `Imports (Out-Degree: 4):` collections.abc, gitgalaxy.core.function_population, gitgalaxy.core.spatial_correlation, gitgalaxy.metrics, gitgalaxy.standards, gitgalaxy.standards.fidelity_table, logging, math...
  * `Imported By (In-Degree: 17):` (Excluded from Brief to save tokens)

### `gitgalaxy/core/prism.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: 0.0 IQR)
- **Magnitude:** 1970.58 | **LOC:** 1805 | **CtrlFlow:** 37.1% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **146** in-repo importer(s); it depends on **9**; blast radius 5.128; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (99.7%), Test Surface (formerly Verification) (80.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (66.5%)
- **Documentation Coverage:** 12.5% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_strip_single_line_comments` **(Many-Argument Workhorses)** (Impact: 145.7)
    * *Intent:* """ Single-line comment stripper for the "line_exclusive" family, driven by each language's own real...
  * `_strip_single_line_comments_positional` **(Many-Argument Workhorses)** (Impact: 143.1)
    * *Intent:* """Positional sibling of `_strip_single_line_comments`: same per-line masking and carry-quote discip...
  * `_strip_positional_comments` **(Many-Argument Workhorses)** (Impact: 100.7)
  * `_compile_regex_matrix` **(Many-Argument Workhorses)** (Impact: 95.2)
  * `_mask_perl_line_positional` **(Many-Argument Workhorses)** (Impact: 75.4)
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 281 instances
* *State Mutation (weighted view):* 892
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 365`, `structural_boundaries: 173`, `args: 36`, `func_start: 34`, `class_start: 3`
* *Risk/State:* `safety_bypasses: 34`, `state_mutation: 330`, `planned_debt: 2`, `fragile_debt: 4`, `duplicate_logic: 2`
* *Architecture:* `api: 10`, `import: 13`
* *Defense:* `safety: 4`, `doc: 33`, `immutability_locks: 3`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 5.128
  * `Choke Point (Betweenness):` 0.000287 | `Ripple Effect (Closeness):` 0.078711
  * `Imports (Out-Degree: 5):` gitgalaxy.core, gitgalaxy.core.cobol_source_format, gitgalaxy.standards.language_standards, gitgalaxy.standards.language_standards._prism_c_family, gitgalaxy.standards.language_standards._prism_nested, gitgalaxy.standards.language_standards._prism_scripting, logging, re...
  * `Imported By (In-Degree: 146):` (Excluded from Brief to save tokens)

### `.github/workflows/equivalence-e2e.yml` (YAML | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: N/A IQR)
- **Magnitude:** 1743.7 | **LOC:** 646 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **6**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `Name the Db2 image cache entry (` **(Many-Argument Workhorses)** (Impact: 652.4)
    * *Intent:* # #7002: a shard's Db2-backed proof (cbsa-updacc) starts the Db2 container; its cold icr.io pull tim...
  * `Fetch the Spring Boot parent POM and the Db2 JDBC driver, retried (` **(Many-Argument Workhorses)** (Impact: 524.6)
    * *Intent:* # #8723: Central throttled the runner past the in-test -U retry (#8375) and a shard failed on the Sp...
  * `Load or build the oracle image, and check it against its pin (` **(Many-Argument Workhorses)** (Impact: 478.8)
  * `Every shard passed, or the plan proved none was needed` **(I/O & Config Routines)** (Impact: 14.5)
  * `Plan the shards` **(I/O & Config Routines)** (Impact: 13.7)
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9, checkout@3d3c42e5aac5ba805825da76410c181273ba90b1, setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880, setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0, upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `tests/cics_crucible/ports/pc-wizard/PCCONF/overlay/cobolrt/Cobol.java` (JAVA | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_4` (Drift: N/A IQR)
- **Magnitude:** 1636.42 | **LOC:** 1657 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **7**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `inspect` **(Many-Argument Workhorses)** (Impact: 65.5)
    * *Intent:* /** * INSPECT target with its phrases in the order written. The phrases act on the original text; wi...
  * `unstring` **(Many-Argument Workhorses)** (Impact: 55.2)
    * *Intent:* /** * UNSTRING src [DELIMITED BY delims] INTO intos... [WITH POINTER pointer] [TALLYING IN tallying]...
  * `isNumeric` **(Compute Cores)** (Impact: 54.3)
    * *Intent:* // [rule RT-CBL-CLASS-NUMERIC]
  * `alnumToDisplay` **(Stateful Encapsulated Methods)** (Impact: 46.0)
    * *Intent:* /** * An alphanumeric item MOVEd into a zoned (USAGE DISPLAY) numeric one, as libcob 3 (cob_move_alp...
  * `moveBytes` **(Stateful Encapsulated Methods)** (Impact: 37.3)
    * *Intent:* // [rule RT-CBL-MOVE-ELEMENTARY]
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` java.math.BigDecimal, java.math.BigInteger, java.math.RoundingMode, java.nio.charset.Charset, java.util.ArrayList, java.util.Arrays, java.util.List
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `gitgalaxy/core/aperture.py` (PYTHON | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_4` (Drift: 0.0 IQR)
- **Magnitude:** 1612.3 | **LOC:** 1663 | **CtrlFlow:** 33.5% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **32** in-repo importer(s); it depends on **11**; blast radius 1.767; role: Pure Producer (Foundation)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.4%), Test Surface (formerly Verification) (80.0%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (49.1%)
- **Documentation Coverage:** 17.5676% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `_check_artifact_integrity` **(Many-Argument Workhorses)** (Impact: 145.2)
  * `_part_verdict` **(Stateful Encapsulated Methods)** (Impact: 57.1)
    * *Intent:* """Section 1 of _ignore_verdict for the path's i-th part: the block reason, or None."""
  * `evaluate_path_integrity` **(Many-Argument Workhorses)** (Impact: 51.0)
    * *Intent:* """ [GATE 1: Perimeter Gating (Zero-I/O Path Evaluation)] Performs high-speed path analysis to build...
  * `_has_definitions` **(Many-Argument Workhorses)** (Impact: 50.4)
    * *Intent:* """#5460: True when the file carries `need` function definitions outside any data table. The payload...
  * `_ignore_verdict` **(Many-Argument Workhorses)** (Impact: 45.2)
    * *Intent:* """ Determines if the path is in a blocked, ignored, or dynamically infected sector. Implements stan...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 219 instances
* *State Mutation (weighted view):* 719
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 355`, `structural_boundaries: 272`, `args: 57`, `func_start: 57`, `class_start: 9`
* *Risk/State:* `safety_bypasses: 32`, `state_mutation: 281`
* *Architecture:* `io: 22`, `api: 23`, `import: 11`
* *Defense:* `safety: 35`, `doc: 51`, `sync_locks: 2`, `immutability_locks: 37`
* *Network Topology:*
  * `Ecosystem Role:` Pure Producer (Foundation) | `Dependency Blast Radius (PageRank):` 1.767
  * `Choke Point (Betweenness):` 9.3e-05 | `Ripple Effect (Closeness):` 0.058165
  * `Imports (Out-Degree: 4):` fnmatch, gitgalaxy.core.dense_source, gitgalaxy.core.model_magic, gitgalaxy.core.source_text, gitgalaxy.standards.gitgalaxy_config, gitgalaxy.standards.language_standards, logging, os...
  * `Imported By (In-Degree: 32):` (Excluded from Brief to save tokens)

### `tests/cics_crucible/ports/pc-return-immediate/PCIMMA/overlay/cobolrt/Cobol.java` (JAVA | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_4` (Drift: N/A IQR)
- **Magnitude:** 1608.38 | **LOC:** 1583 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **7**
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `inspect` **(Many-Argument Workhorses)** (Impact: 65.5)
    * *Intent:* /** * INSPECT target with its phrases in the order written. The phrases act on the original text; wi...
  * `unstring` **(Many-Argument Workhorses)** (Impact: 55.2)
    * *Intent:* /** * UNSTRING src [DELIMITED BY delims] INTO intos... [WITH POINTER pointer] [TALLYING IN tallying]...
  * `isNumeric` **(Compute Cores)** (Impact: 54.3)
  * `alnumToDisplay` **(Stateful Encapsulated Methods)** (Impact: 46.0)
    * *Intent:* /** * An alphanumeric item MOVEd into a zoned (USAGE DISPLAY) numeric one, as libcob 3 (cob_move_alp...
  * `moveBytes` **(Stateful Encapsulated Methods)** (Impact: 37.2)
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` java.math.BigDecimal, java.math.BigInteger, java.math.RoundingMode, java.nio.charset.Charset, java.util.ArrayList, java.util.Arrays, java.util.List
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `scripts/media/scan_flow_explainer.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 1480.88 | **LOC:** 1344 | **CtrlFlow:** 22.9% | **Authorship Centralization:** 100.0%
- **Blast Radius:** changing it is visible to **1** in-repo importer(s); it depends on **19**; blast radius 0.139; role: Transceiver (Middle-Tier)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.7%), Complexity Load (formerly Cognitive Load) (62.8%), Connectivity (formerly Api Exposure) (57.5%)
- **Documentation Coverage:** 70.7865% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `flow_frames` **(Many-Argument Workhorses)** (Impact: 55.4)
    * *Intent:* """The flow reveals left to right at a constant speed (the clock is linear too). The dots travel as ...
  * `load` **(Many-Argument Workhorses)** (Impact: 43.2)
  * `frame` **(Many-Argument Workhorses)** (Impact: 41.9)
  * `build_flow` **(Compute Cores)** (Impact: 41.8)
    * *Intent:* """Node bars (x, y0, y1) and ribbons between them, in 1x pixels. Ribbon thickness = files (a floor k...
  * `draw_labels_rainbow` **(Many-Argument Workhorses)** (Impact: 39.3)
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 226 instances
* *Api Near Db Sink:* 1 instances
* *State Mutation (weighted view):* 756
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 265`, `structural_boundaries: 140`, `args: 51`, `func_start: 45`
* *Risk/State:* `safety_bypasses: 23`, `high_risk_execution: 3`, `state_mutation: 304`, `duplicate_logic: 2`
* *Architecture:* `io: 16`, `api: 44`, `import: 18`
* *Defense:* `doc: 14`, `cleanup: 1`
* *Network Topology:*
  * `Ecosystem Role:` Transceiver (Middle-Tier) | `Dependency Blast Radius (PageRank):` 0.139
  * `Choke Point (Betweenness):` 0.0 | `Ripple Effect (Closeness):` 0.000246
  * `Imports (Out-Degree: 1):` PIL, __future__, _brand, and, argparse, colorsys, datetime, gitgalaxy.standards.language_standards...
  * `Imported By (In-Degree: 1):` (Excluded from Brief to save tokens)

### `tests/equivalence/cics/ggcics_taskcontrol.c` (C | Tier 1.5 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_8` (Drift: N/A IQR)
- **Magnitude:** 1374.74 | **LOC:** 955 | **CtrlFlow:** 0.0% | **Authorship Centralization:** 0.0%
- **Blast Radius:** isolated in the scanned graph -- no in-repo artifact imports it and it imports none
- **Top Surface Vectors:** None above 0%
- **Documentation Coverage:** 0.0% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `GGCSTRT` **(Many-Argument Workhorses)** (Impact: 133.7)
  * `GGCDLAY` **(Compute Cores)** (Impact: 83.7)
    * *Intent:* /* #4950: DELAY (IBM, EXEC CICS DELAY), as CicsTask.delay / delayMillis: GG-FLAGS INTERVAL (GG-NUM h...
  * `GGCFETCH` **(Compute Cores)** (Impact: 64.9)
    * *Intent:* /* #4884, #4950: FETCH ANY / FETCH CHILD(token) (IBM, EXEC CICS FETCH), as CicsTask.fetch: GG-FLAGS ...
  * `GGCRTRV` **(Many-Argument Workhorses)** (Impact: 59.6)
  * `GGCPOST` **(Many-Argument Workhorses)** (Impact: 39.2)
    * *Intent:* /* POST INTERVAL(hhmmss) | TIME(hhmmss) (GG-NUM) | AFTER / AT HOURS MINUTES SECONDS (GG-HOURS / GG-M...
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* None
* *Risk/State:* None
* *Architecture:* None
* *Defense:* None
* *Network Topology:*
  * `Ecosystem Role:` Unknown | `Dependency Blast Radius (PageRank):` n/a
  * `Choke Point (Betweenness):` n/a | `Ripple Effect (Closeness):` n/a
  * `Imports (Out-Degree: 0):` None
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

### `scripts/media/translation_flow_explainer.py` (PYTHON | Tier 2 | AI Safe: 0.0%)
- **Global Archetype:** `file_cluster_6` (Drift: 0.0 IQR)
- **Magnitude:** 1361.82 | **LOC:** 912 | **CtrlFlow:** 45.5% | **Authorship Centralization:** 100.0%
- **Blast Radius:** nothing in-repo imports it (entrypoint or orphan); it depends on **13**; blast radius 0.108; role: Pure Consumer (Orchestrator)
- **Top Surface Vectors:** Mutation Surface (formerly State Flux) (100.0%), Guard Balance (formerly Safety Score) (98.5%), Complexity Load (formerly Cognitive Load) (73.5%), Historical Churn (predictive layer, promotion pending #2987) (formerly Churn) (21.7%)
- **Documentation Coverage:** 72.2222% of unit weight undocumented
**Top Internal Functions/Classes:**
  * `loop_text` **(Many-Argument Workhorses)** (Impact: 134.6)
  * `load` **(Compute Cores)** (Impact: 109.3)
    * *Intent:* # --- data -----------------------------------------------------------------------------------------...
  * `static_layer` **(Compute Cores)** (Impact: 71.6)
    * *Intent:* """Shapes only, supersampled: lit[key] is 'off' | 'on' | 'done' for every pill, loop and edge stage....
  * `clock_bar` **(Many-Argument Workhorses)** (Impact: 69.3)
  * `pill_text` **(Many-Argument Workhorses)** (Impact: 63.5)
    * *Intent:* """The pill's title, its lines (the counts appear when its stage is done, or tick while it runs) and...
**Contextual Mitigations & Amplifications:**
* *Amplified Cascading Flux:* 151 instances
* *State Mutation (weighted view):* 496
**Structural Signatures (Net Mitigated Signals):**
* *Structure:* `branch: 342`, `structural_boundaries: 84`, `args: 38`, `func_start: 36`
* *Risk/State:* `safety_bypasses: 8`, `high_risk_execution: 2`, `state_mutation: 194`
* *Architecture:* `io: 10`, `api: 36`, `import: 13`
* *Defense:* `safety: 1`, `doc: 11`
* *Network Topology:*
  * `Ecosystem Role:` Pure Consumer (Orchestrator) | `Dependency Blast Radius (PageRank):` 0.108
  * `Choke Point (Betweenness):` 0.0 | `Ripple Effect (Closeness):` 0.0
  * `Imports (Out-Degree: 1):` PIL, __future__, _brand, argparse, colorsys, json, math, pathlib...
  * `Imported By (In-Degree: 0):` None (Orphan / Entrypoint)

## 12. ARCHITECTURAL DRIFT ANOMALIES & ANTI-PATTERNS
> **AI CONTEXT:** Pay close attention to 'Anti-Pattern' files. These files blend in globally (Low Global Drift), but heavily violate the standard conventions of their native programming language (High Local Drift). 'Mixed-Responsibility' files sit perfectly between two global archetypes (Delta <= 0.9 IQR), indicating a violation of the Single Responsibility Principle.

*No highly conflicted/drifting files detected within the 0.9 IQR threshold.*

## 12.5 STRATEGIC REFACTORING TARGETS (Volatility & Authorship Centralization)
> **AI CONTEXT:** Use these intersections to recommend pragmatic next steps. Risk is exponentially worse when combined with high churn (frequent edits) or high authorship centralization (single points of failure).

### 🔥 The Hotspot Matrix (High Volatility + High Risk)
These files are messy, complex, and modified frequently. They are the primary source of developer friction.

- `gitgalaxy/core/detector.py` -> Churn: **100.0%** | Cog Load: 65.8138% | Debt: 11.0172%
- `gitgalaxy/core/call_resolver.py` -> Churn: **80.2%** | Cog Load: 71.4312% | Debt: 8.0994%
- `gitgalaxy/galaxyscope.py` -> Churn: **76.47%** | Cog Load: 62.8689% | Debt: 8.765%
- `gitgalaxy/core/network_risk_sensor.py` -> Churn: **72.87%** | Cog Load: 54.0443% | Debt: 0.0%
- `gitgalaxy/core/prism.py` -> Churn: **66.51%** | Cog Load: 56.2605% | Debt: 35.56%

### 👤 Key Person Dependencies (High Impact + Siloed Knowledge)
These are massive, load-bearing files written almost entirely by a single developer. They represent severe 'Bus Factor' risk.

- `gitgalaxy/core/detector.py` -> **Joe Esquibel** (99.4% isolated ownership) | Magnitude: 23899.44
- `gitgalaxy/core/call_resolver.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 7945.44
- `gitgalaxy/galaxyscope.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 4825.12
- `gitgalaxy/core/network_risk_sensor.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 4079.52
- `gitgalaxy/core/literal_shields.py` -> **Joe Esquibel** (100.0% isolated ownership) | Magnitude: 3722.56

## 12.8 SYSTEMIC NETWORK BOTTLENECKS (N-Dimensional Topology)
> **AI CONTEXT:** These metrics cross-multiply Network Graph Theory against Risk Exposure to identify the exact mechanisms of runtime failure.

### ☣️ Cascading State Flux (Betweenness * State Flux)
These files act as structural bridges between components, but possess highly volatile, mutating state. They cause unpredictable side-effects for all downstream consumers.

- `gitgalaxy/core/detector.py` -> **Severity: 0.283** (Bridge: 0.0028 * Flux: 100.0%)
- `gitgalaxy/core/mainframe_boundary.py` -> **Severity: 0.194** (Bridge: 0.0019 * Flux: 100.0%)
- `gitgalaxy/tools/cobol_to_cobol/galaxy_ir.py` -> **Severity: 0.134** (Bridge: 0.0013 * Flux: 100.0%)
- `gitgalaxy/core/network_risk_sensor.py` -> **Severity: 0.122** (Bridge: 0.0012 * Flux: 100.0%)
- `gitgalaxy/galaxyscope.py` -> **Severity: 0.099** (Bridge: 0.001 * Flux: 100.0%)

### 🃏 House of Cards (Closeness * Error Risk)
These files are deeply embedded (1 or 2 hops from the entire codebase) but possess high error exposure. A runtime exception here will cascade instantly across the application.

- `gitgalaxy/core/source_text.py` -> **Severity: 16.416** (Embedded: 0.1692 * Error Risk: 97.0416%)
- `gitgalaxy/standards/language_standards/identifiers.py` -> **Severity: 13.159** (Embedded: 0.1325 * Error Risk: 99.3102%)
- `gitgalaxy/core/cobol_source_format.py` -> **Severity: 12.001** (Embedded: 0.1207 * Error Risk: 99.4527%)
- `gitgalaxy/core/ebcdic_dbcs.py` -> **Severity: 11.99** (Embedded: 0.1215 * Error Risk: 98.6853%)
- `gitgalaxy/core/invocation_resolver.py` -> **Severity: 10.817** (Embedded: 0.1084 * Error Risk: 99.8341%)

### 🙈 Opaque Critical Nodes (Dependency Blast Radius * Doc Risk)
These are 'Core Architecture Nodes' that the entire ecosystem relies upon, but they lack human intent, documentation, or ownership metadata. Modifying them is flying blind.

- `gitgalaxy/core/ebcdic_dbcs.py` -> **Severity: 838.268** (Blast Radius: 20.491 * Doc Risk: 40.9091%)
- `gitgalaxy/standards/language_standards/identifiers.py` -> **Severity: 785.48** (Blast Radius: 19.637 * Doc Risk: 40.0%)
- `gitgalaxy/standards/language_standards/_shared_patterns.py` -> **Severity: 524.867** (Blast Radius: 7.873 * Doc Risk: 66.6667%)
- `gitgalaxy/tools/cobol_to_java/det/cobolrt/CobolProfile.java` -> **Severity: 484.873** (Blast Radius: 6.667 * Doc Risk: 72.7273%)
- `gitgalaxy/tools/cobol_to_java/det/cobolrt/Funcs.java` -> **Severity: 405.066** (Blast Radius: 12.152 * Doc Risk: 33.3333%)

## 13. MAINFRAME SYSTEM FACTS (Named Relations & Record Layouts)
> **AI CONTEXT:** Named mainframe relations the structural signal counts flatten -- the call graph (`CALL`/CICS `LINK`·`XCTL`/JCL `EXEC PGM=`), the dataset boundary (`SELECT…ASSIGN` + `OPEN` modes, JCL `DD`→dataset), and record layouts (COBOL DATA DIVISION items, PL/I `DECLARE`d structures). BMS screen maps (every field's position, length and attributes, `screen_field_data`) are the 3270 UI surface. These are the schema of the system: use them to trace which program runs which, which dataset a job binds, and the shape of the records that flow between them. Extracted by the engine (`core/mainframe_boundary.py`) and carried in the master DB (`call_site_data`/`dataset_data`/`record_data`); resolution to files is redone per scan.

- **Coverage:** `185` files carry mainframe facts -- `390` call sites, `116` dataset bindings, `4759` record items.

- **DB2 schemas:** `24` columns of `EXEC SQL DECLARE ... TABLE` (inline or DCLGEN members), full shape in `sql_table_data`.

- **DB2 table access:** `131` embedded SQL statements touching `15` tables (SELECT/INSERT/UPDATE/DELETE, cursors, host variables) in `sql_statement_data`; the program x table read/write matrix is `GalaxyIR.sql_table_access()`.

- **CICS resources:** `263` CSD `DEFINE` records (FILE→DSNAME, TDQUEUE, DB2TRAN→DB2ENTRY→PLAN, MAPSET, LIBRARY, ...), full attributes in `csd_resource_data`.

- **CICS operations:** `168` EXEC CICS operations naming a resource (`10` CHANNEL, `29` CONTAINER, `30` FILE, `86` MAP, `9` QUEUE, `4` WEB); verb, direction, VALUE-resolved name and INTO/FROM record in `cics_resource_data`.

- **CICS task control:** `19` commands (`6` DELAY, `5` FETCH CHILD, `7` RUN, `1` START); child transid (or its STRING-built pattern), channel, CHILD/REQID token and timing in `cics_task_data`.

### `tests/cobol_mainframe/refraction_excerpts/cics-banking-sample-application-cbsa/src/base/cobol_src/BANKDATA.cbl` (COBOL)
- **Calls:** `CALL CEEGMT`, `CALL CEEDATM`
- **Datasets:** `VSAM(OUTPUT)`
- **Record layouts (186 items):** `TITLE-ALPHABET (37)`, `HOST-ACCOUNT-ROW (33)`, `TIME-DATA (13)`, `WS-CURRENT-DATE-DATA (11)`, `CUSTOMER-RECORD-STRUCTURE⟵CUSTOMER-FILE (4)`, `HOST-CONTROL-ROW (4)`, `DISP-LOT (3)`, `CUSTOMER-VSAM-STATUS (3)`, `PARM-BUFFER (3)`, `FORENAMES (2)`, `STREET-NAME-TREES (2)`, `STREET-NAME-ROADS (2)` … (+61 more)
- **DB2 table access:** `CONTROL (insert/delete)`, `ACCOUNT (insert/delete)`
- **Keyed files:** `CUSTOMER-FILE INDEXED/RANDOM key CUSTOMER-KEY`
- **Data moves:** 402 (ADD 9, COMPUTE 23, DIVIDE 4, INITIALIZE 1, MOVE 333, STRING 28, UNSTRING 4); most-fed items `CUSTOMER-ADDRESS`, `CUSTOMER-NAME`, `HV-CONTROL-NAME`, `DISP-SQLCD`, `FORENAMES-PTR`, `WS-SQLCODE-DISPLAY`
- **Unit of work:** `3` commit / `0` rollback points; handlers none; `0/0` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/aws-mainframe-modernization-carddemo/app/cpy-bms/COCRDLI.CPY` (COBOL)
- **Record layouts (544 items):** `CCRDLIAI (272)`, `CCRDLIAO (272)`

### `tests/equivalence/ims/fixture/DLICMD.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (165 items):** `PCB1 (10)`, `PCB2 (10)`, `C-DDQ (6)`, `C-DQP (6)`, `C-DQ (6)`, `C-DQQ (6)`, `C-EQ2 (6)`, `C-EQ3 (6)`, `C-DQ9 (6)`, `C-CDE (5)`, `C-CE2 (4)`, `C-CS2 (4)` … (+43 more)
- **Data moves:** 181 (MOVE 181); most-fed items `W-IO`
- **IMS DL/I:** `F-GU C-DL`, `F-GN S-DEPT`, `F-GU C-DF`, `F-GU C-DN`, `F-GU S-DEPT,C-EL`, `F-GU C-DQ,C-EL`, `F-GU S-DEPT,C-EFL`, `F-GU S-DEPT,S-EMP,C-SKL`, `F-ISRT C-DQ,C-EF`, `F-GU C-DP,S-EMP`, `F-GNP`, `F-GU S-DEPT,C-EP`, `F-GU C-DQP,S-EMP`, `F-GU C-CE2`, `F-GU C-CS2`, `F-GU C-CE9`, `F-GU C-CE3`, `F-GU C-DD,C-ED,S-SKL`, `F-GN C-ED,S-SKL`, `F-GU C-DD,S-EMP`, `F-GU C-DD`, `F-GU C-DDQ,C-ED,S-SKL`, `F-GU C-DDP,S-EMP`, `F-GNP C-ED,S-SKL`, `F-GHU C-DD,S-EMP`, `F-GU C-DK`, `F-GU C-DQQ,S-EMP`, `F-GN C-EK`, `F-GNP C-SK`, `F-GHU C-DQQ,C-EK`, `F-GU S-DEPT,C-EKL`, `F-GU C-DU,S-EMP`, `F-GU C-DU,C-EQ2`, `F-GU C-DV,C-EV`, `F-GU S-DEPT,C-EU`, `F-GN C-DU,S-PROJ`, `F-GU C-DV`, `F-GNP S-EMP`, `F-GNP S-SKL`, `F-GNP C-EV,S-SKL`, `F-GU C-DU,C-EQ3`, `F-GHU C-DDN,S-EMP`, `F-REPL`, `F-GU S-DEPT,S-EMP`, `F-GU S-DEPT`, `F-GHU C-DD,C-EDN`, `F-ISRT C-DD,S-EMP`, `F-GU C-CN1`, `F-GU C-CN2`, `F-ISRT C-DD,C-ED,S-SKL`, `F-GU C-CN4`, `F-ISRT C-DQ,C-ED,S-SKL`, `F-GU C-CN3`, `F-GU C-CN5`, `F-ISRT C-DQ9,C-ED,S-SKL`

### `tests/cobol_mainframe/refraction_excerpts/cics-banking-sample-application-cbsa/src/base/cobol_src/BNK1CAC.cbl` (COBOL)
- **Calls:** `RETURN TRANSID OMEN`, `RETURN TRANSID OCAC`, `LINK WS-ABEND-PGM`, `LINK CREACC`
- **COMMAREA passed:** `RETURN TRANSID OCAC ← WS-COMM-AREA LENGTH(32)`, `LINK ABNDPROC ← ABNDINFO-REC`, `LINK CREACC ← SUBPGM-PARMS`
- **Record layouts (98 items):** `SUBPGM-PARMS (16)`, `DATE-REFORMED (10)`, `WS-FAIL-INFO (8)`, `WS-ORIG-DATE-GRP (6)`, `WS-ORIG-DATE-GRP-X (6)`, `WS-TIME-DATA (6)`, `FLAGS (5)`, `WS-COMM-AREA (5)`, `DFHCOMMAREA (5)`, `COMM-DOB-SPLIT (4)`, `MORE-STRING-CONVS (4)`, `WS-CICS-WORK-AREA (3)` … (+17 more)
- **CICS operations:** `MAP BNK1CA (read/write)`
- **Compiler options:** `TRUNC(STD)`
- **Data moves:** 315 (ADD 2, COMPUTE 2, INITIALIZE 16, MOVE 191, STRING 102, SUBTRACT 2); most-fed items `ABND-TIME`, `ABND-FREEFORM`, `ABND-DATE`, `ABND-RESP2CODE`, `ABND-RESPCODE`, `ABND-TASKNO-KEY`
- **Unit of work:** `0` commit / `0` rollback points; handlers none; `7/8` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/aws-mainframe-modernization-carddemo/app/cbl/COCRDLIC.cbl` (COBOL)
- **Calls:** `XCTL LIT-MENUPGM`, `XCTL CCARD-NEXT-PROG`, `RETURN TRANSID LIT-THISTRANID`
- **COMMAREA passed:** `XCTL COMEN01C ← CARDDEMO-COMMAREA`, `XCTL CCARD-NEXT-PROG ← CARDDEMO-COMMAREA`, `RETURN TRANSID CCLI ← WS-COMMAREA LENGTH(LENGTH OF WS-COMMAREA)`
- **Record layouts (129 items):** `WS-MISC-STORAGE (79)`, `WS-THIS-PROGCOMMAREA (27)`, `WS-CONSTANTS (20)`, `DFHCOMMAREA (2)`, `WS-COMMAREA (1)`
- **CICS operations:** `MAP CCRDLIA (read/write)`, `FILE CARDDAT (browse/read)`
- **Data moves:** 237 (ADD 3, COMPUTE 1, INITIALIZE 8, MOVE 222, SUBTRACT 3); most-fed items `CDEMO-LAST-MAP`, `CDEMO-FROM-PROGRAM`, `CDEMO-LAST-MAPSET`, `WS-EDIT-SELECT`, `CDEMO-FROM-TRANID`, `CCARD-NEXT-MAP`
- **Unit of work:** `0` commit / `0` rollback points; handlers none; `4/8` RESP results tested

### `tests/cobol_mainframe/port_invariance/cics-banking-sample-application-cbsa/cobol/INQACC.cbl` (COBOL)
- **Calls:** `LINK WS-ABEND-PGM`
- **COMMAREA passed:** `LINK ABNDPROC ← ABNDINFO-REC`
- **Record layouts (90 items):** `RETURNED-DATA (14)`, `HOST-ACCOUNT-ROW (13)`, `NCS-ACC-NO-STUFF (8)`, `DB2-DATE-REFORMAT (6)`, `WS-ORIG-DATE-GRP (6)`, `WS-ORIG-DATE-GRP-X (6)`, `WS-TIME-DATA (6)`, `WS-CICS-WORK-AREA (3)`, `DATA-STORE-TYPE (3)`, `ACCOUNT-KY (3)`, `ACCOUNT-KY2 (3)`, `EXIT-BROWSE-LOOP (1)` … (+18 more)
- **DB2 table access:** `ACCOUNT (read)`
- **Data moves:** 191 (INITIALIZE 9, MOVE 123, STRING 59); most-fed items `ABND-TIME`, `ABND-FREEFORM`, `ABND-DATE`, `ABND-RESP2CODE`, `ABND-RESPCODE`, `ABND-TASKNO-KEY`
- **Unit of work:** `0` commit / `1` rollback points; handlers `ABEND->ABEND-HANDLING`; `1/1` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/cics-genapp/base/src/ssmap.bms` (BMS)
- **Screen maps:** `SSMAPC1 (12 named / 41 fields)`, `SSMAPP1 (15 named / 52 fields)`, `SSMAPP2 (13 named / 45 fields)`, `SSMAPP3 (12 named / 42 fields)`, `SSMAPP4 (22 named / 66 fields)`, `SSMAPP5 (10 named / 33 fields)`

### `tests/cobol_mainframe/refraction_excerpts/aws-mainframe-modernization-carddemo/app/cbl/CORPT00C.cbl` (COBOL)
- **Calls:** `RETURN TRANSID WS-TRANID`, `CALL CSUTLDTC`, `XCTL CDEMO-TO-PROGRAM`
- **COMMAREA passed:** `RETURN TRANSID CR00 ← CARDDEMO-COMMAREA`, `XCTL CDEMO-TO-PROGRAM ← CARDDEMO-COMMAREA`
- **Record layouts (81 items):** `WS-VARIABLES (40)`, `JOB-DATA (31)`, `CSUTLDTC-PARM (8)`, `DFHCOMMAREA (2)`
- **CICS operations:** `QUEUE JOBS (write)`, `MAP CORPT0A (read/write)`
- **Job submission:** `JOB TRNRPT00`, `EXEC PROC=TRANREPT`
- **Data moves:** 162 (ADD 2, COMPUTE 7, INITIALIZE 11, MOVE 134, STRING 8); most-fed items `WS-MESSAGE`, `WS-NUM-99`, `PARM-END-DATE-1`, `PARM-END-DATE-2`, `PARM-START-DATE-1`, `PARM-START-DATE-2`
- **Unit of work:** `0` commit / `0` rollback points; handlers none; `1/2` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/zopeneditor-sample/multiroot/sam/SAM1.cbl` (COBOL)
- **Calls:** `CALL SAM2`
- **Datasets:** `CUSTFILE(INPUT)`, `CUSTOUT(OUTPUT)`, `TRANFILE(INPUT)`, `CUSTRPT(OUTPUT)`
- **Record layouts (121 items):** `REPORT-TOTALS (17)`, `WS-FIELDS (15)`, `RPT-HEADER1 (14)`, `SYSTEM-DATE-AND-TIME (10)`, `RPT-STATS-DETAIL (9)`, `RPT-CRUNCH-RECORD (7)`, `MSG-TRAN-SCALE-1 (5)`, `MSG-TRAN-SCALE-2 (5)`, `RPT-STATS-CUST-DETAIL (5)`, `ERR-MSG-BAD-TRAN (4)`, `ERR-MSG-BAD-TRAN-2 (4)`, `RPT-TRAN-DETAIL1 (4)` … (+7 more)
- **Data moves:** 124 (ACCEPT 4, ADD 11, COMPUTE 12, INITIALIZE 1, MOVE 75, WRITE 21); most-fed items `REPORT-RECORD`, `RPT-NUM-TRAN-ERR`, `ERR-MSG-DATA2`, `RPT-NUM-CUST`, `RPT-NUM-TRAN-PROC`, `RPT-NUM-TRANS`

### `tests/cobol_mainframe/refraction_excerpts/cics-genapp/base/src/lgipdb01.cbl` (COBOL)
- **Calls:** `LINK LGSTSQ`
- **COMMAREA passed:** `LINK LGSTSQ ← ERROR-MSG LENGTH(LENGTH OF ERROR-MSG)`, `LINK LGSTSQ ← CA-ERROR-MSG LENGTH(LENGTH OF CA-ERROR-MSG)`
- **Record layouts (75 items):** `DB2-OUT-INTEGERS (28)`, `ERROR-MSG (13)`, `WS-HEADER (8)`, `TSAREA (7)`, `DB2-IN-INTEGERS (4)`, `CA-ERROR-MSG (3)`, `WS-COMMAREA-LENGTHS (3)`, `ABS-TIME (1)`, `TIME1 (1)`, `DATE1 (1)`, `MINUS-ONE (1)`, `END-POLICY-POS (1)` … (+4 more)
- **DB2 table access:** `POLICY (read)`, `COMMERCIAL (read)`, `ENDOWMENT (read)`, `HOUSE (read)`, `MOTOR (read)`
- **Data moves:** 146 (ADD 13, INITIALIZE 11, MOVE 122); most-fed items `WS-REQUIRED-CA-LEN`, `CA-POLICY-COMMON`, `CA-COMMERCIAL`, `DB2-B-CRIMEPERIL`, `DB2-B-CRIMEPREMIUM`, `DB2-B-FIREPERIL`
- **Unit of work:** `0` commit / `0` rollback points; handlers none; `0/0` RESP results tested

### `tests/equivalence/ims/fixture/DLILVL.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (72 items):** `PCB1 (10)`, `PCB2 (10)`, `Q-DEPT (6)`, `Q-EMP (6)`, `Q-SAL (6)`, `Q-NAME (6)`, `Q-NOFLD (6)`, `IOA-EMP (5)`, `W-STEP (1)`, `W-LEN (1)`, `W-KFB (1)`, `W-IO (1)` … (+13 more)
- **Data moves:** 65 (ADD 2, MOVE 63); most-fed items `W-LEN`, `W-IO`, `W-KFB`
- **IMS DL/I:** `F-GU Q-DEPT`, `F-GNP`, `F-GN S-DEPT`, `F-GN`, `F-GU Q-DEPT,Q-EMP`, `F-GU Q-DEPT,Q-SAL`, `F-GU Q-DEPT,Q-NAME`, `F-GU S-DEPT,Q-EMP`, `F-GNP S-SKILL`, `F-ISRT Q-DEPT,S-EMP`, `F-ISRT S-DEPT`, `F-GHU Q-DEPT,Q-EMP`, `F-REPL`, `F-DLET`, `F-GU S-NOSEG`, `F-GU S-DEPT,Q-NOFLD`, `F-BAD`, `F-GU`

### `tests/cobol_mainframe/refraction_excerpts/aws-mainframe-modernization-carddemo/app/cpy-bms/CORPT00.CPY` (COBOL)
- **Record layouts (208 items):** `CORPT0AI (104)`, `CORPT0AO (104)`

### `tests/cobol_mainframe/refraction_excerpts/zopeneditor-sample/COBOL/SAM1.cbl` (COBOL)
- **Calls:** `CALL SAM2`
- **Datasets:** `CUSTFILE(INPUT)`, `CUSTOUT(OUTPUT)`, `TRANFILE(INPUT)`, `CUSTRPT(OUTPUT)`
- **Record layouts (104 items):** `REPORT-TOTALS (15)`, `WS-FIELDS (15)`, `RPT-HEADER1 (14)`, `SYSTEM-DATE-AND-TIME (10)`, `RPT-STATS-DETAIL (9)`, `MSG-TRAN-SCALE-1 (5)`, `MSG-TRAN-SCALE-2 (5)`, `ERR-MSG-BAD-TRAN (4)`, `ERR-MSG-BAD-TRAN-2 (4)`, `RPT-TRAN-DETAIL1 (4)`, `RPT-STATS-HDR2 (4)`, `RPT-STATS-HDR3 (4)` … (+4 more)
- **Data moves:** 93 (ACCEPT 4, ADD 7, COMPUTE 7, MOVE 60, WRITE 15); most-fed items `REPORT-RECORD`, `ERR-MSG-DATA2`, `RPT-NUM-TRAN-ERR`, `RPT-NUM-TRAN-PROC`, `RPT-NUM-TRANS`, `CSTOUT-CONTACT-REC`

### `tests/cobol_mainframe/port_invariance/cics-banking-sample-application-cbsa/cobol/DBCRFUN.cbl` (COBOL)
- **Calls:** `LINK WS-ABEND-PGM`
- **COMMAREA passed:** `LINK ABNDPROC ← ABNDINFO-REC`
- **Record layouts (88 items):** `HOST-ACCOUNT-ROW (14)`, `HOST-PROCTRAN-ROW (10)`, `WS-PASSED-DATA (7)`, `DB2-DATE-REFORMAT (6)`, `WS-ORIG-DATE-GRP (6)`, `WS-ORIG-DATE-GRP-X (6)`, `WS-TIME-DATA (6)`, `DATA-STORE-TYPE (4)`, `WS-CICS-WORK-AREA (3)`, `DESIRED-ACC-KEY (3)`, `SYSIDERR-RETRY (1)`, `FILE-RETRY (1)` … (+21 more)
- **DB2 table access:** `ACCOUNT (read/update)`, `PROCTRAN (insert)`
- **Compiler options:** `TRUNC(STD)`
- **Data moves:** 102 (COMPUTE 6, INITIALIZE 4, MOVE 66, STRING 26); most-fed items `ABND-TIME`, `ABND-FREEFORM`, `SQLCODE-DISPLAY`, `ABND-DATE`, `ABND-RESP2CODE`, `ABND-RESPCODE`
- **Unit of work:** `0` commit / `2` rollback points; handlers `ABEND->ABEND-HANDLING`; `2/2` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/zopeneditor-sample/COBOL/SAM1LIB.cbl` (COBOL)
- **Calls:** `CALL SAM2`
- **Datasets:** `CUSTFILE(INPUT)`, `CUSTOUT(OUTPUT)`, `TRANFILE(INPUT)`, `CUSTRPT(OUTPUT)`
- **Record layouts (79 items):** `WS-FIELDS (15)`, `RPT-HEADER1 (14)`, `RPT-STATS-DETAIL (9)`, `MSG-TRAN-SCALE-1 (5)`, `MSG-TRAN-SCALE-2 (5)`, `ERR-MSG-BAD-TRAN (4)`, `ERR-MSG-BAD-TRAN-2 (4)`, `RPT-TRAN-DETAIL1 (4)`, `RPT-STATS-HDR2 (4)`, `RPT-STATS-HDR3 (4)`, `RPT-STATS-HDR4 (4)`, `WORK-VARIABLES (3)` … (+2 more)
- **Data moves:** 93 (ACCEPT 4, ADD 7, COMPUTE 7, MOVE 60, WRITE 15); most-fed items `REPORT-RECORD`, `ERR-MSG-DATA2`, `RPT-NUM-TRAN-ERR`, `RPT-NUM-TRAN-PROC`, `RPT-NUM-TRANS`, `CSTOUT-CONTACT-REC`

### `tests/cobol_mainframe/refraction_excerpts/dsf/src/R0010301.pli` (PLI)
- **Calls:** `XCTL R0010420`, `XCTL R0010426`, `XCTL R0010101`, `RETURN TRANSID TRANSKODE`, `LINK K410C002`
- **COMMAREA passed:** `XCTL R0010420 ← KOM_OMR`, `XCTL R0010426 ← KOM_OMR`, `XCTL R0010101 ← KOM_OMR`, `RETURN TRANSID TRANSKODE ← KOM_OMR`, `LINK K410C002 ← ACF2_KOM_PRG`
- **Record layouts (18 items):** `W01_IDENT_DEF (3)`, `COMMAREA_PEKER (1)`, `IDENT_PEKER (1)`, `BMSMAPBR (1)`, `IDENT_BIT (1)`, `W01_CICSINFO (1)`, `W01_CICS_NAVN (1)`, `W01_PSB_NAVN (1)`, `W01_BRUKER_ID (1)`, `W01_CICSINDEX (1)`, `W01_TERMINAL (1)`, `W01_ROLLE (1)` … (+4 more)
- **CICS operations:** `MAP S001013 (read/write)`, `MAP S001015 (write)`, `MAP S001014 (write)`, `MAP S001I04 (write)`, `MAP S00101E (write)`, `MAP S001I01 (write)`, `MAP S001481 (write)`, `MAP S001181 (write)`, `MAP S001230 (write)`, `MAP S001151 (write)`, `MAP S0010R (write)`, `MAP S001012 (write)`
- **Data moves:** 137 (ASSIGN 137); most-fed items `KOM_OMR.PCB_UIB_PEKER`, `S001013O.CICS_INFOO`, `S001013O.FUNKSJONSKODEO`, `ACF2_KOM_PRG.I_FUNKSJON`, `ATK_KOM_PTR`, `DIV_PARAM_OMR.ATK_ROLLE`
- **Unit of work:** `0` commit / `0` rollback points; handlers `ERROR->FEILBEH`; `0/0` RESP results tested

### `tests/cobol_mainframe/refraction_excerpts/aws-mainframe-modernization-carddemo/app/cbl/CBACT01C.cbl` (COBOL)
- **Calls:** `CALL COBDATFT`, `CALL CEE3ABD`
- **Datasets:** `ACCTFILE(INPUT)`, `OUTFILE(OUTPUT)`, `ARRYFILE(OUTPUT)`, `VBRCFILE(OUTPUT)`
- **Record layouts (66 items):** `OUT-ACCT-REC⟵OUT-FILE (12)`, `ARR-ARRAY-REC⟵ARRY-FILE (6)`, `WS-ACCT-REISSUE-DATE (6)`, `VBRC-REC2 (5)`, `FD-ACCTFILE-REC⟵ACCTFILE-FILE (3)`, `ACCTFILE-STATUS (3)`, `OUTFILE-STATUS (3)`, `ARRYFILE-STATUS (3)`, `VBRCFILE-STATUS (3)`, `IO-STATUS (3)`, `TWO-BYTES-ALPHA (3)`, `IO-STATUS-04 (3)` … (+9 more)
- **Keyed files:** `ACCTFILE-FILE INDEXED/SEQUENTIAL key FD-ACCT-ID`
- **Data moves:** 74 (ADD 4, INITIALIZE 2, MOVE 66, READ 1, SUBTRACT 1); most-fed items `IO-STATUS`, `ARR-ACCT-CURR-BAL`, `IO-STATUS-04`, `VBR-REC`, `APPL-RESULT`, `ARR-ACCT-ID`

### `tests/cobol_mainframe/port_invariance/aws-mainframe-modernization-carddemo/cobol/CBTRN01C.cbl` (COBOL)
- **Calls:** `CALL CEE3ABD`
- **Datasets:** `DALYTRAN(INPUT)`, `CUSTFILE(INPUT)`, `XREFFILE(INPUT)`, `CARDFILE(INPUT)`, `ACCTFILE(INPUT)`, `TRANFILE(INPUT)`
- **Record layouts (55 items):** `FD-TRAN-RECORD⟵DALYTRAN-FILE (3)`, `FD-CUSTFILE-REC⟵CUSTOMER-FILE (3)`, `FD-XREFFILE-REC⟵XREF-FILE (3)`, `FD-CARDFILE-REC⟵CARD-FILE (3)`, `FD-ACCTFILE-REC⟵ACCOUNT-FILE (3)`, `FD-TRANFILE-REC⟵TRANSACT-FILE (3)`, `DALYTRAN-STATUS (3)`, `CUSTFILE-STATUS (3)`, `XREFFILE-STATUS (3)`, `CARDFILE-STATUS (3)`, `ACCTFILE-STATUS (3)`, `TRANFILE-STATUS (3)` … (+9 more)
- **Keyed files:** `CUSTOMER-FILE INDEXED/RANDOM key FD-CUST-ID`, `XREF-FILE INDEXED/RANDOM key FD-XREF-CARD-NUM`, `CARD-FILE INDEXED/RANDOM key FD-CARD-NUM`, `ACCOUNT-FILE INDEXED/RANDOM key FD-ACCT-ID`, `TRANSACT-FILE INDEXED/RANDOM key FD-TRANS-ID`
- **Data moves:** 78 (ADD 12, MOVE 63, READ 3); most-fed items `IO-STATUS`, `IO-STATUS-04`, `ACCT-ID`, `FD-ACCT-ID`, `FD-XREF-CARD-NUM`, `IO-STATUS-0403`

### `tests/cobol_mainframe/refraction_excerpts/cics-async-api-credit-card-application-example/src/ASYNCPNT.cbl` (COBOL)
- **Calls:** `RUN TRANSID CREDIT-CHECK-TRAN`, `RUN TRANSID GET-ADDR-TRAN`, `RUN TRANSID CSSTATUS-TRAN`, `RUN TRANSID GET-NAME-TRAN`, `RUN TRANSID DB-CACHE-TRAN`
- **Record layouts (87 items):** `PRINT-LINE (26)`, `CONTAINER-NAMES (8)`, `TRANSIDS (8)`, `CHILD-TOKENS (8)`, `RETURN-CHANNELS (8)`, `RETURN-DATA (7)`, `PROG-NAMES (6)`, `READ-INPUT (4)`, `ACCOUNT-NUMBER-IN (2)`, `APPLICATION-SUCCESS (1)`, `APPLICATION-FAILED (1)`, `READ-INPUT-LENGTH (1)` … (+7 more)
- **CICS operations:** `CONTAINER INPUTCONTAINER (write)`, `CHANNEL MYCHANNEL (pass)`, `CONTAINER CREDITCHECKCONT (read)`, `CONTAINER GETNAMECONTAINER (read)`, `CONTAINER GETVIPSTATUS (read)`, `CONTAINER GETADDRCONTAINER (read)`, `CONTAINER GETPOSTCODE (read)`, `CONTAINER ASYNCPNT (read/write)`
- **CICS task control:** `RUN ICCK`, `RUN GETA`, `RUN STUS`, `RUN GETN`, `FETCH CHILD`, `RUN UPDB`
- **Compiler options:** `TRUNC(STD)`
- **Data moves:** 15 (MOVE 15); most-fed items `ACCOUNT-NUM`, `APPLICATION-RESULT`, `CUST-NO-IN`, `RESULT-TEXT`
- **Unit of work:** `0` commit / `0` rollback points; handlers none; `0/9` RESP results tested

### `tests/equivalence/ims/fixture/DLIBOOL.cbl` (COBOL)
- **Calls:** `CALL CBLTDLI`
- **Record layouts (100 items):** `Q2 (14)`, `Q4 (14)`, `Q1 (10)`, `Q3 (10)`, `Q6 (10)`, `Q7 (10)`, `PCB1 (10)`, `PCB2 (10)`, `Q5 (6)`, `W-Q (1)`, `W-IO (1)`, `IOA (1)` … (+3 more)
- **Data moves:** 17 (MOVE 17); most-fed items `W-IO`
- **IMS DL/I:** `F-GU S-DEPT,Q1`, `F-GN Q1`, `F-GU S-DEPT,Q2`, `F-GU S-DEPT,Q3`, `F-GU S-DEPT,Q4`, `F-GU S-DEPT,Q5`, `F-GU S-DEPT,Q6`, `F-GU S-DEPT,Q7`

*(+165 more files with mainframe facts; full detail in `record_data`/`call_site_data`/`dataset_data`.)*

- **Mainframe skeleton completeness:** 45% (mean channel ratio; channel table in the audit report, section 7). Top missing inputs: application programs (source or load-module list) (123 gaps); BMS map sources (58 gaps); JCL and PROC libraries (25 gaps).

## 14. PROJECT IDIOM WRAPPERS (Hidden Literal Vocabulary)
> **AI CONTEXT:** Project-local helpers that wrap a literal primitive (print, abort, allocation). Their call sites are NOT in the literal signal counts above -- read a low `debug_prints`/`panics_and_aborts`/`memory_alloc` count together with this list. Full detail in `wrapper_data`.

- **`debug_prints`:** 154 literal sites + 258 sites through wrappers = 412
- **`memory_alloc`:** 0 literal sites + 14 sites through wrappers = 14
- **`panics_and_aborts`:** 244 literal sites + 263 sites through wrappers = 507

- `refuse` (function, debug_prints, primitive): 103 call sites in 1 files -- `tests/equivalence/ims/ggdli.c`
- `refuse` (function, panics_and_aborts, primitive): 103 call sites in 1 files -- `tests/equivalence/ims/ggdli.c`
- `refuse` (function, debug_prints, primitive): 43 call sites in 1 files -- `tests/equivalence/le_conditions/ceecond.c`
- `refuse` (function, panics_and_aborts, primitive): 43 call sites in 1 files -- `tests/equivalence/le_conditions/ceecond.c`
- `refuse` (function, debug_prints, primitive): 35 call sites in 1 files -- `tests/equivalence/mq/ggmq.c`
- `refuse` (function, panics_and_aborts, primitive): 35 call sites in 1 files -- `tests/equivalence/mq/ggmq.c`
- `refuse` (function, debug_prints, primitive): 10 call sites in 1 files -- `tests/equivalence/le/le_time.c`
- `refuse` (function, panics_and_aborts, primitive): 10 call sites in 1 files -- `tests/equivalence/le/le_time.c`
- `_fail` (function, debug_prints, primitive): 9 call sites in 1 files -- `gitgalaxy/tools/readiness/assess.py`
- `refuse` (function, debug_prints, primitive): 9 call sites in 1 files -- `tests/equivalence/le/ceencod.c`
- `refuse` (function, debug_prints, primitive): 9 call sites in 1 files -- `tests/equivalence/le/ggtiot.c`
- `refuse` (function, panics_and_aborts, primitive): 9 call sites in 1 files -- `tests/equivalence/le/ceencod.c`
*(+37 more in `wrapper_data`.)*

## 15. FUNCTION CALL RESOLUTION (Call Graph Confidence)
> **AI CONTEXT:** Each function's callee names, linked to the definition they most plausibly mean. *scoped* = same class/file, an imported file, or a class-qualified call; *unique* = the only definition in the repository; *ambiguous* = several candidates or an untyped receiver (never a graph edge); *external* = defined nowhere here (built-ins, packages). A high scoped/unique share means the resolver made a confident choice, not that the choice was correct; resolution accuracy is measured separately (gitgalaxy#3332). Detail in `fcall_data` / `fcall_rate_data`.

- **Repository:** 196811 call pairs -- scoped 29.9%, unique 0.2%, ambiguous 19.6%, external 50.3%

| Language | Pairs | Scoped | Unique | Ambiguous | External |
|---|---|---|---|---|---|
| python | 168377 | 28.7% | 0.0% | 19.1% | 52.2% |
| java | 25118 | 37.1% | 0.1% | 24.8% | 38.0% |
| c | 2674 | 33.0% | 11.4% | 4.9% | 50.7% |
| cobol | 391 | 93.1% | 0.8% | 1.3% | 4.9% |
| jcl | 117 | 0.0% | 0.0% | 0.0% | 100.0% |
| javascript | 88 | 11.4% | 0.0% | 0.0% | 88.6% |
| go | 33 | 6.1% | 0.0% | 0.0% | 93.9% |
| pli | 13 | 84.6% | 15.4% | 0.0% | 0.0% |

## APPENDIX A. STRUCTURAL SURFACE LEXICON (EQUATIONS & CONTEXT)
> **How the SAST Engine Calculates the Structural Surface Profile (Lower 0 - Higher Surface Presence 100%):**
> Most scores use a Sigmoid curve based on density (Hits / LOC) to prevent massive files from mathematically hiding their flaws. These 13 vectors are activity/content surface meters -- they describe what is present in a file, not the probability of a defect. The temporal-crucible validation record (gitgalaxy#2982, ~3,550 scanned snapshots, two repositories, pre-registered) tested the per-file-standing-risk claim to exhaustion and found it does not hold; see docs/vectors.md for the full record and gitgalaxy#2991 for the rename this drove. `risk_*` names remain the underlying column/key names for schema compatibility -- see the 'formerly' aliases below.
> 
> 1. **Complexity Load** (formerly Cognitive Load Exposure)**:** Measures the mental effort required for a developer to read and understand the file. `Density(Branches + (Flux * 2) + Async/Danger)` mitigated by `Doc Coverage`.
> 2. **Guard Balance** (formerly Error & Exception Risk Exposure)**:** Measures structural integrity and resilience against runtime errors. `Net Exposure = (Danger + Safety_Neg + Flux) - (Safety + Tests + Docs)`.
> 3. **Debt Markers** (formerly Tech Debt Exposure)**:** Measures the density of developer-annotated structural stress. `Density(TODOs [1x] + FIXMEs/Hacks [3x] + Empty Stubs [0.5x])`.
> 4. **Test Surface** (formerly Verification Risk Exposure)**:** Evaluates test coverage by comparing a function's structural complexity against the scope of the tests validating it.
> 5. **Connectivity** (formerly API Risk Exposure)**:** Measures the public surface area of a module. `Ratio(API Hits / Total Functions & Classes)`.
> 6. **Concurrency Surface** (formerly Concurrency Risk Exposure)**:** Measures the density of asynchronous operations, threading, and parallel execution logic.
> 7. **Mutation Surface** (formerly State Flux Risk Exposure)**:** Measures the frequency of data mutation and variable reassignment.
> 8. **Dead Code Surface** (formerly Commented Logic (dead code))**:** Measures the presence of abandoned, commented-out logic blocks.
> 9. **Spec Alignment** (formerly Spec Match Risk Exposure)**:** Measures how closely code aligns with formal specifications or architectural requirements.
> 10. **Historical Stability** (formerly Stability; predictive layer, promotion pending #2987)**:** Measures the recency of edits relative to the repository's entire lifespan. Part of the family the validation record actually supports as predictive -- currently ablated to zero in every scan (`GITGALAXY_DISABLE_GIT_HISTORY`, temporal-crucible#29).
> 11. **Historical Churn** (formerly Deep Churn; predictive layer, promotion pending #2987)**:** Measures the historical volatility and frequency of modification. Same predictive-layer status and ablation caveat as Historical Stability above.
> 12. **Documentation Surface** (formerly Documentation Risk Exposure)**:** Of the units extracted from a file, the weight-share a reader cannot recover from documentation -- public units count double, runtime-dynamic units count more, and a folder-level documentation umbrella shields the whole file. A ratio over units, not a density over lines; files with no extracted units have no value.
> 13. **Indentation Consistency:** Measures formatting alignment (Tabs vs. Spaces). Provided for codebase standardization context, not a functional risk.
> 
> **--- THE SECURITY & VULNERABILITY LENS ---**
> 14. **Obfuscation & Evasion Risk:** Measures the density of obfuscated logic, packed strings, and non-standard encoding.
> 15. **Logic Bomb / Sabotage Risk:** Measures condition-heavy execution leading to destructive OS, memory, or process commands.
> 16. **Injection Surface Risk Exposure:** Measures external network/I/O input flowing directly into dynamic execution contexts (XSS, SQLi, RCE).
> 17. **Memory Corruption Risk Exposure:** Measures the density of raw pointer math and manual memory allocations (Buffer Overflows, UAF).
> 18. **Credential Material** (formerly Secrets Risk Exposure)**:** Measures the presence of hardcoded credentials exposed to logs or globals.
> 
> **--- STRUCTURAL MAGNITUDE (NOT RISK) ---**
> **19. Function Magnitude (Impact Score):** Measures the physical footprint and 'heaviness' of a specific function. `((BranchHits + 1) * (Args + 1) + (0.05 * LOC)) * 10`. This is NOT a risk score.
> **20. File Magnitude (Total Impact):** Measures the total structural impact of a file. `Sum(Function Impacts) + API + Concurrency + Flux + (LOC / 50)`. This is NOT a risk score.

## AI SYSTEM INSTRUCTIONS (OUTPUT FORMAT)
> **CRITICAL TONE DIRECTIVE:** Stay in the Senior Technical Storyteller persona from Section 1. Use grounded, professional software engineering terminology (e.g., coupling, cohesion, technical debt, single responsibility) woven into a cohesive narrative -- not a dry, disconnected bullet-point audit. DO NOT use sci-fi, dramatic, or sensational jargon (e.g., 'Trojan', 'violently violates', 'parasitic', 'chimeric'). Be objective and factual, but write like you're explaining the codebase to a colleague, not filing a verdict.
> **When the user asks for an architectural review, structure your response using these directives:**
> 1. **Information Flow & Purpose (The Executive Summary):** Synthesize the overarching purpose of the codebase. Trace the information flow by analyzing the Top Dependencies ('Imports' and 'Imported By') and the Language Composition. Explain how the system's archetype drives its design, but only mention Z-Score deviations if they are highly abnormal.
> 2. **Notable Structures & Architecture:** Discuss the architecture based on the Dependency Graph. Identify the foundational load-bearers (highest inbound connections) versus the fragile orchestrators (highest outbound imports).
> 3. **Security & Vulnerabilities:** Immediately surface any critical threats flagged in the `AI THREAT INTELLIGENCE (XGBoost)` section. If none exist, briefly confirm the repository is secure from recognized structural threats.
> 4. **Outliers & Extremes:** Focus strictly on statistical anomalies. Highlight files or directory groups with high Structural Magnitude combined with a wide Blast Radius, severe Z-Scores (Architectural Drift), or extreme spikes in individual surface vectors (like Mutation Surface or Complexity Load). Do NOT sum the surface vectors together or treat any total of them as a score -- they are independently scaled meters in different units (#3112). Ignore normal, healthy code.
> 5. **Recommended Next Steps (Refactoring for Stability):** Provide 2-3 highly specific, pragmatic suggestions focused strictly on reducing outliers. Instruct the user on how to refactor high Z-score files, decouple massive central nodes, or mitigate extreme risk exposures to stabilize the system's architecture.
