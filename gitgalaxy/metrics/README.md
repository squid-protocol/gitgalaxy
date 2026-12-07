# GitGalaxy Metrics: Heuristic Synthesis & Statistical Auditing

[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **metrics**

This folder holds the scoring code: it turns the raw counts from `core/` and the git history into per-file vectors and archetypes.

The vectors are the Structural Surface Profile (formerly called "risk vectors"; see [`docs/vectors.md`](../../docs/vectors.md) for the rename record and evidence).

## Why counts are adjusted for context

A raw hit says nothing about where it sits. An execution command inside an unimported sandbox script counts the same as one in a primary routing controller.

The metrics code works on one rule: **Structural Surface Profile vectors are calculated metrics derived from structural hits; they are not the hits themselves.** The engine applies dampeners (like testing umbrellas, network isolation, and documentation shields) to raw signals. For example, a high "mutation surface" (formerly "state flux") signal in a file with 100% test coverage and zero downstream dependents has its surface reading dampened. These vectors describe activity and content, not defect probability — see [`docs/vectors.md`](../../docs/vectors.md) for the validation record behind that distinction (#2991, #2982).

---

## The What: Core Modules & Data Flow

The modules in this directory run in constant or linear time. Disk I/O and regex matching have already finished in the `core/` phase.

### 1. `signal_processor.py` (The Mathematical Core)
The primary heuristic synthesis engine. It translates raw structural hits into the 13-vector Structural Surface Profile, with dimensions such as Debt Markers (formerly Technical Debt), Complexity Load (formerly Cognitive Load), and Mutation Surface (formerly State Flux). The underlying `risk_*` DB columns and JSON keys are unchanged; see [`docs/vectors.md`](../../docs/vectors.md).
* **Dual-Axis Anomaly Detection:** Evaluates threats using both global repository baselines and local language models. It leverages **Architectural Drift (Z-Score)** to mathematically flag files that blend in globally but violate their local ecosystem's structural norms.
* **AI Topology:** Counts LLM orchestration tools, vector databases and execution loops to describe the repository's AI footprint. It does not claim a prompt-injection-to-execution path: that detector was removed as unprovable without data-flow analysis (#1020, #1102).

### 2. `statistical_auditor.py` (The Quality Gate)
A statistical gatekeeper designed to protect downstream machine learning models and LLMs from context poisoning.
* **Anomaly Quarantine:** Calculates the Median Absolute Deviation (MAD) of logic density across the assembled repository graph. Files that fall outside mathematical norms (e.g., massive auto-generated JSON dumps masquerading as code) are automatically quarantined and dropped before they can distort the final architectural map.

### 3. `chronometer.py` (The Temporal Engine)
Static code analysis is often blind to human behavior. The Chronometer bridges this gap by merging temporal Git telemetry with structural static analysis.
* **Authorship Centralization:** Extracts Git volatility, churn velocity, and ownership entropy without requiring heavy dependency parsing. By cross-referencing code mass with developer churn, the engine calculates centralization—identifying critical, load-bearing files authored and understood entirely by a single developer.

### 4. `tensor_scanner.py` (The AI Infrastructure Auditor)
As repositories increasingly embed local AI models, standard parsers crash attempting to evaluate gigabyte-scale binaries.
* **Zero-RAM Auditing:** Performs binary header audits on local model weights (`.gguf`, `.safetensors`). It surgically extracts architectural metadata without loading the massive weights into system memory, safely visualizing AI infrastructure without risking OS-level crashes.

### 5. `archetype_classifier.py` + `archetype_parity.py` (Archetype Classification)
* **`archetype_classifier.py`:** Classifies each file and the repository into a composition archetype from the frozen brains in `gitgalaxy/standards/archetype_brains/` (`analysis_lens.FILE_ARCHETYPE_BRAIN` / `REPO_ARCHETYPE_BRAIN`). Features are percentile-ranked against each brain's frozen reference quantiles, so one scan reproduces the corpus ranks. Pure Python, so it runs in zero-dependency mode.
* **`archetype_parity.py`:** The parity gate between the offline trainers (gitgalaxy-population-analyses) and this engine (#3125): it recomputes the brain's `feature_contract_sha` and checks a loaded brain's features and dimensionality against what the engine can compute, so a refrozen brain cannot drift silently. A brain swap is not golden-neutral (see `CLAUDE.md`).

### 6. `nativeness.py` (Nativeness Conformance Scoring, #3123)
* Measures how closely a scanned project's file-level composition archetype mix matches a pinned real-language reference corpus (`gitgalaxy/standards/archetype_brains/nativeness_baselines.json`, starting with `java-spring-boot` from `spring-projects/spring-boot`).
* Computes Jensen-Shannon distance (`nativeness_score = 1 - sqrt(JSD_base2)`), total variation distance, cosine similarity, per-bucket excess deltas, data-driven per-file offenders, and a one-line conformance verdict (`CONFORMANT` / `MIXED` / `NON-NATIVE`). Pure Python, works on in-memory `parsed_files` or scanned `*_galaxy_master.db` files (`tests/tools/nativeness_score.py`).

---

## Engineering Highlights (Architectural Defenses)

If you are evaluating the `metrics/` architecture, these are the bounds each module enforces:

* **Zombie Process & FD Leak Prevention (`chronometer.py`):** Parsing a decade-long Git log for a monolithic repository can exhaust a CI runner's memory and stall its CPU. We enforce a dual-axis kill switch (volume targets and hard timeouts) via buffered `Popen` streams. To prevent zombie processes, we execute strict `SIGKILL` and `communicate()` flushing, ensuring OS file descriptors are cleanly released even when the stream is aborted early.
* **Heuristic Extension Consensus (`statistical_auditor.py`):** Certain file extensions (`.h`, `.m`) are ambiguous across languages (C vs. C++ vs. Objective-C). Instead of guessing, the engine surveys the macro-state of the repository. If 80% of the repository's confidently parsed `.h` files are confirmed as C++, the auditor mathematically forces all ambiguous headers to align with the ecosystem consensus, resolving collisions dynamically without AST compilation.
* **The Impossible Density Law (`statistical_auditor.py`):** Normal human code rarely sustains > 1.5 structural signature hits per physical line. If a file sustains > 3.0 across 30+ lines, it is treated as minified, obfuscated, or packed with embedded binaries. The auditor catches these "Packed Payloads" and shunts them out of the standard risk pool, preventing malicious obfuscation from hiding in the noise.
* **Zero-RAM Exhaustion Guards (`tensor_scanner.py`):** A malicious actor can craft a tiny `.safetensors` file claiming its JSON header is 500 GB, which exhausts memory when a Python parser attempts to read it. Our tensor scanner reads strictly the first 8 bytes to extract the header size and enforces a hard 100 MB cap, keeping memory use bounded to $O(1)$ space regardless of what the file claims its header size is.
