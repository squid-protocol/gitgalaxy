# GitGalaxy Standards: Heuristics Registry & Calibration Layer

[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **standards**

This folder holds the rules as data: the per-language regex definitions, the scoring constants, the security thresholds and the configuration defaults.

No scan logic, file I/O or graph resolution lives in this directory. It defines the rule sets that the orchestrator, the Prism, the Signal Processor and the Security Lens read.

## How the rules are bounded

The scanner uses no parser, so it can read fragmented, legacy or uncompiled code. Regular expressions can backtrack catastrophically (ReDoS), so the dictionaries in this directory follow these rules:

### 1. ReDoS Safety & Strict Bounding
The regex dictionaries defined in the `language_standards/` package strictly prohibit unbounded quantifiers (like `.*` or `\s+`) in high-risk zones. To safely leap across multi-line function declarations and modern attribute stacking (e.g., C++23 `[[attributes]]` or Java `@Annotations`), the engine utilizes strict boundary limits. It enforces rigid numeric clamps (e.g., `{0,5}`) and mutually exclusive character sets, guaranteeing O(1) or linear O(N) evaluation time per match.

### 2. Bayesian Confidence Hierarchy
Inferring a file's language purely by its extension leads to catastrophic collisions (e.g., `.m` being Objective-C, MATLAB, or Mathematica). `language_lens.py` resolves these collisions without a parser. It builds a Bayesian confidence score by cross-referencing sibling files, structural neighborhood context, and package manifests, only falling back to an expensive lexical scan if the file's identity drops below a strict ambiguity threshold.

### 3. Contextual Threat Calibration (Architectural Anomaly Detection)
Standard OS shell execution is expected in a bash script but highly anomalous in a React frontend component. `analysis_lens.py` defines an **Ecosystem Mismatch Matrix** that dynamically multiplies threat scores when an asset exhibits behaviors hostile to its native architecture (e.g., detecting C-style memory pointers inside a Node.js web layer), flagging it as an anomaly worth review.

### 4. Structural Impact Score Normalization
Machine-generated files (e.g., Swagger JSONs, Webpack chunks, Protobuf definitions) can be very large. `analysis_lens.py` holds modifiers that reduce the calculated Structural Impact Score of generated code. This keeps generated files from skewing repository metrics.

---

## Data-Driven Configuration

The scan logic is separate from the constants that govern it. This directory exposes the tuning variables, from sigmoid curve slopes and anomaly thresholds to path modifiers.

* **Risk Equation Tuning (`RISK_EQUATION_TUNING`):** Parameters (sigmoid slopes, offsets, clamps, and threshold floors) for multiple risk dimensions. The math curves for `cognitive_load`, `concurrency`, or `injection_surface` can be stretched or compressed independently.
* **Path & Impact Modifiers (`PATH_MODIFIERS`):** Regex-targeted multipliers that increase or decrease Structural Impact Scores based on domain context (e.g., dampening UI framework cognitive load by 0.50x, or multiplying global state manipulation by 1.15x).
* **Security & Ecosystem Matrices:** Baseline weights for systems vs. web vs. infrastructure, and cross-ecosystem mismatch penalties (e.g., `systems_in_web`).
* **Hardware & Ingestion Limits:** Operational ceilings like `MAX_FILE_SIZE_MB`, `MAX_LINE_LENGTH`, `HANDSHAKE_LOOKAHEAD_LIMIT`, and `NESTED_PEEL_LIMIT` that bound how much work the engine does on one file.

Each default can be overridden to reduce false positives for a given environment (see `config_resolver.py` below).

To scan an untrusted package, pass `--paranoid` to tighten the secrets-exposure scoring (it changes no other check). To support an in-house language, add a definition to `language_standards/`. The engine reads it at run time with no change to the scan code.

---

## Core Configurations (Module Breakdown)

Each file in this directory serves a distinct calibration purpose for the downstream engines:

* **`gitgalaxy_config.py` (Global Ingestion Firewall):** Defines the ingestion boundaries. It houses the Import Policy Gate configurations (approved vs. blacklisted imports), global file denylists, X-Ray binary scanner bypasses, and physical file-size clamps.
* **`language_lens.py` (Identity Classifier):** Assigns an "Identity Lock" to each file. It defines the multi-tiered confidence hierarchy, resolving extension collisions by weighing exact filename matches against Contextual Baselines.
* **`language_standards/` (Structural Signature Registry):** A package with one file per language under `languages/` (79 as of 2026-12-06), assembled by `__init__.py` into the `LANGUAGE_DEFINITIONS` registry every downstream engine imports. Each per-language file defines exactly how to slice that language into Branch Logic, State Flux, High-Risk Execution, and Object Declarations using ReDoS-safe regular expressions; cross-language shared pieces (`LENS_CONFIG`, `PRISM_CONFIG`, the `GLOBAL_*` debt/AI-SDK detectors, `PROJECT_OVERRIDES`) live in their own sibling modules. See `how_to_add_a_language.md` for the registration mechanics.
* **`analysis_lens.py` (Mathematical Constants & Threat Policies):** The repository of Threat Policies, Sigmoid Curve tuning, and K-Means clustering medians. It sets how raw structural signals are converted into the normalized per-file vectors ([`docs/vectors.md`](../../docs/vectors.md)).
* **`signal_contracts.py` (Count Contracts):** What one hit of each structural signal means, stated once per signal and independent of language (rendered at [`docs/signal_contracts.md`](../../docs/signal_contracts.md); `tests/signal_contract_audit.py` keeps the rules' comments in step).
* **`string_evidence.py` (String Masking):** Which keyword-family rules read string literals. A string is masked for every code-stream rule in python, the brace-sliced languages and the 38 languages with their own shield in `gitgalaxy/core/literal_shields.py` (the `outside_literals` scope filter is the default); this module holds the exempt families, the masked languages and the `READS_STRINGS_*` allowlist, one reason per entry (`tests/test_string_mask_default.py` pins it).
* **`fidelity_table.py` (Fidelity Coefficients):** Per-language, per-signal coefficients that scale the credit a detected hit earns, so identical planted defense earns identical credit in every language (#2716).
* **`config_resolver.py` (Config Merge):** The single entry point that merges `gitgalaxy_config.py` defaults with `.galaxyscope.yaml` and CLI overrides (#333).
* **`stdlib_modules.py` / `system_headers.py` (Typosquat Exemptions):** Standard-library module and system header names the typosquat radar never tests as suspects (#4982, #4547).
* **`yaml_reader.py` (Strict YAML Subset):** A small reader for GitGalaxy's own config files that works without PyYAML and rejects anything outside its subset (#3613).
* **`mq.py`:** The IBM MQ calls (MQI) GitGalaxy models, the one list the det translator and the MQ model tests read (#4892).
* **`vendor_catalog.py` (Mainframe Vendor & System Catalog):** Declarative catalog of third-party mainframe vendor products (Adabas, Datacom/DB, CA Gen, Connect:Direct, Easytrieve, File-AID) and IBM/z/OS system runtimes/utilities/copybooks with verified documentation URLs, suggested actions, and generated-code flags (#11992). Consumed by `galaxy_ir`, `job_flow`, `gap_prevalence`, `completeness_report`, and `gitgalaxy assess`.
* **`cics_security.py` (CICS Security Model):** The untrusted sources, conduits, sensitive sinks and narrow sanitizers of a CICS COBOL estate, each cited to the IBM manual for its release, with every verb the burned estates use classified or listed as not security-relevant (#8606, step 1; no detection is claimed or measured yet).
* **`cics/` and `cobol/` (Rules as Data):** The CICS command spec ([`cics/README.md`](cics/README.md), #4270) and the COBOL language and runtime rule tables (MOVE, COMPARE, ARITH, STRING, FUNC, EDIT, SORT, HFP; #4712).
* **`archetype_brains/` and `fact_channel_confidence.json`:** The frozen file/repo archetype brains (shipped as package data; swapping one is not golden-neutral) and the per-field field-testing record the skeleton export ships.
* **`language_addition_costs.jsonl` / `.md`:** The cost ledger for each language addition, with its notes ([`language_addition_costs.md`](language_addition_costs.md)).
* **`how_to_add_a_language.md` (Adding a Language):** The recipe for a new language definition, including the LLM prompt used to draft its ReDoS-safe rules.

---

## Adding a Language

The scanner uses no parser, so a new language needs no grammar. It needs one definition file under `language_standards/`. (The one parser in the package is tree-sitter, installed by the `translator` extra for the COBOL-to-Java translator; a scan never imports it.)

The steps and the LLM prompt are in **[Adding a New Language](how_to_add_a_language.md)**.
