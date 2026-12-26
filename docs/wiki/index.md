---
description: "Open-source engine that maps the structure, dependencies and risk of any repository in 50+ languages without compiling it, plus COBOL-to-Java tools."
title: "Code Structure Analysis for 50+ Languages, No Build"
---
# 🌌 GitGalaxy Documentation

**Code is art. Logic is art. Systems engineering is art.**

GitGalaxy is a high-velocity, deterministic function-level knowledge graph engine designed for planetary-scale codebases. 

While the project is widely recognized for its interactive 3D WebGL visualizer—which renders repositories as explorable galaxies—this visualizer is ultimately just a presentation layer. The true core of the project is the **blAST Engine** (Bypassing LLMs and ASTs): a polyglot structural physics engine that extracts the architectural heuristics of 50+ languages simultaneously without requiring compilation.

---

## 🧭 Where should I start?

GitGalaxy is a massive ecosystem. Choose your entry point based on your operational domain:

### 🛡️ For Enterprise Architects & DevSecOps
If you are looking to secure supply chains, audit AI agents, and generate compliance artifacts, start here:
* 📜 [The SHBOM Standard (Structural Health Bill of Materials)](01-07-the-shbom-standard.md)
* 🤖 [Autonomous AI Guardrails (Dev Agent Firewall)](01-08-autonomous-ai-guardrails.md)
* ⏱️ [The Continuous Delta Paradigm (CI/CD Integration)](01-09-the-continuous-delta-paradigm.md)
* 🗄️ [Cookbook: Enforce a Import Policy Gate](cookbook/enforce-import-policy-gate.md)

### 🏦 For Legacy Modernization Teams
If you are tasked with breaking apart 40-year-old IBM monoliths without using an emulator:
* 🌉 [The Legacy Bridge (Mainframe Modernization Philosophy)](01-04-the-legacy-bridge.md)
* 🕸️ [The DAG Architect (Topological Execution Mapping)](05-08-dag-architect.md)
* ☕ [Cookbook: Refactoring COBOL into Spring Boot](cookbook/map-cobol-monoliths.md)

### ⚙️ For Systems Engineers (The Physics & Proofs)
If you want to understand the mathematics driving the engine and the empirical proofs that validate our AST-free approach:
* 🔬 [The blAST Paradigm (Heuristics vs. ASTs vs. LLMs)](01-03-the-blast-paradigm.md)
* ⚖️ [Claim 10: The Heuristic vs. AST Paradigm](03-10-claim-10-ast-vs-heuristic-parsing.md)
* 🔎 [Claim 11: Multi-Signal Language Detection (Inference With Provenance)](03-11-claim-11-multi-signal-detection.md)
* 🛡️ [Claim 8: Empirical Validation of AST-Free Parsing (The Gauntlets)](03-08-claim-8-empirical-validation-of-ast-free-parsing.md)
* 📐 [The 13-Point Structural Surface Profile](08-01-methodology.md) — formerly "Risk Exposure"; see [the vector reference & validation record](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md) for why the `risk_` framing was retired

---

## ⚙️ The Hub and Spoke Ecosystem

### 1. The Hub: The blAST Engine (GalaxyScope)
A hyper-scale, language-agnostic static analysis CLI. Bypassing traditional ASTs, it parses code at ~100,000 LOC/second using deterministic regular expressions and a multi-phase Physics Engine. It outputs rich JSON telemetry, SQLite databases, and low-token Markdown briefs optimized for AI-agent workflows.

### 2. The Spokes: Enterprise Operations
The core engine powers a massive ecosystem of specialized tools:
* **Legacy Modernization:** Automated pipelines to map, slice, and refactor legacy COBOL into modern Java microservices.
* **Security & Auditing:** a secrets scanner (Vault Sentinel), an SBOM recorder that samples installed packages for anomalies, a Shadow API mapper that compares source routes with the OpenAPI spec, Binary X-Ray, and a dependency firewall. These are tested on planted inputs; none has a measured real-world recall. The firewall gates imports (blacklist or strict allowlist) and `secrets_risk` when it runs inside a `gitgalaxy scan` run; the standalone CLI applies the same gates to the audit JSON of a scan and exits 1 on a counted threat, and [#8432](https://github.com/squid-protocol/gitgalaxy/issues/8432) tracks its enforcement gaps.
* **AI Governance:** heuristics that flag an agent framework import alongside disk or network I/O and few safety checks (over-permissioned agents), and files whose token mass exceeds 8,000 (too large for an agent's context). No classifier or data-flow analysis is involved.

### 3. The Presentation: The Observatory
Drop your `_galaxy_gpu.json` into the free viewer at [GitGalaxy.io](https://gitgalaxy.io) or use the repo's `airgap_observatory`, a standalone WebGPU visualizer. Both visualizers read the JSON contract and render the entire codebase as a procedural 3D galaxy where files are stars, allowing humans to visually map scale and risk exposure instantly.

---

## 📚 Quick Navigation (Popular Starting Points)

This is a curated subset for first-time visitors, not the complete page list -- see the sidebar for the full, always-current navigation.

### Foundation & Claims
* [01-01: Project Overview](01-01-project-overview.md)
* [01-02: GalaxyScope CLI Reference](01-02-galaxyscope-cli-reference.md)
* [01-03: The blAST Paradigm (ASTs vs LLMs)](01-03-the-blast-paradigm.md)
* [01-04: The Legacy Bridge](01-04-the-legacy-bridge.md)
* [01-06: The Structural RAG Graph](01-06-the-structural-rag-graph.md)
* [01-07: The SHBOM Standard](01-07-the-shbom-standard.md)
* [01-08: Autonomous AI Guardrails](01-08-autonomous-ai-guardrails.md)
* [01-09: The Continuous Delta Paradigm](01-09-the-continuous-delta-paradigm.md)
* [03-01: Claim 1 - Search Strategies](03-01-claim-1-search-strategies.md)
* [03-02: Claim 2 - Explicitness](03-02-claim-2-explicitness.md)
* [03-03: Claim 3 - Taxonomy Map](03-03-claim-3-taxonomy-map.md)
* [03-04: Claim 4 - Comparing Languages](03-04-claim-4-comparing-languages.md)
* [03-05: Claim 5 - File Archetypes](03-05-claim-5-file-archetypes.md)
* [03-05b: Composition Archetypes (function → file → repo)](03-05b-composition-archetypes.md)
* [03-06: Claim 6 - Keyword Fingerprinting](03-06-claim-6-keyword-fingerprinting.md)
* [03-07: Claim 7 - Doom Comparisons](03-07-claim-7-doom-comparisons.md)
* [03-08: Claim 8 - AST-Free Empirical Validation](03-08-claim-8-empirical-validation-of-ast-free-parsing.md)
* [03-09: Claim 9 - Universal Logic Extraction](03-09-claim-9-universal-logic-extraction.md)
* [03-10: Claim 10 - AST vs Heuristic Paradigm](03-10-claim-10-ast-vs-heuristic-parsing.md)
* [03-11: Claim 11 - Multi-Signal Language Detection](03-11-claim-11-multi-signal-detection.md)
* [03-20: Future Outlooks](03-20-future-outlooks.md)

### Pipeline & Architecture
* [02-02: Optical Orchestration](02-02-optical-orchestration.md)
* [02-06: Security Lens](02-06-security-lens.md)
* [02-12: Audit Recorder](02-12-audit-recorder.md)
* [06-01: GitGalaxy Configuration](06-01-gitgalaxy-config.md)
* [06-02: Language Standards](06-02-language-standards.md)
* [06-03: Analysis Lens](06-03-analysis-lens.md)

### Security & Threat Intelligence
* [04-00: Security Landscape](04-00-security_landscape.md)
* [04-06: PII Leak Hunter](04-06-pii-leak-hunter.md)

### Legacy Mainframe Refraction
* [05-01: Legacy Refraction Controller](05-01-legacy-refraction-controller.md)
* [05-02: Spring Boot Scaffolding](05-02-spring-boot-scaffolding.md)
* [05-03: Entity & Memory Mapping](05-03-entity-and-memory-mapping.md)
* [05-04: API & Service Contracts](05-04-api-and-service-contracts.md)
* [05-05: Autonomous Agent Tickets](05-05-autonomous-agent-tickets.md)
* [05-06: Batch Test Harness](05-06-batch-test-harness.md)
* [05-07: Mainframe Compiler Forge](05-07-mainframe-compiler-forge.md)
* [05-08: DAG Architect](05-08-dag-architect.md)
* [05-09: ETL Unpacker](05-09-etl-unpacker.md)
* [05-10: Graveyard Reaper (Dead Code Math)](05-10-graveyard-reaper.md)
* [05-11: JCL Meta Auditor](05-11-jcl-meta-auditor.md)
* [05-12: Verified JCL Forge](05-12-zero-trust-jcl-forge.md)
* [05-13: Lexical Patcher](05-13-lexical-patcher.md)
* [05-14: Microservice Slicer](05-14-microservice-slicer.md)
* [05-15: Cloud Schema Forge](05-15-cloud-schema-forge.md)
* [05-16: Anomaly Agent Task Forge](05-16-anomaly-agent-task-forge.md)
* [05-17: System Limits Reporter](05-17-system-limits-reporter.md)
* [05-18: COBOL ↔ Java Scan Parity](05-18-cobol-java-scan-parity.md)
* [05-19: Ported COBOL-to-Java Programs and Their Evidence](05-19-proven-cobol-to-java-ports.md)
* [05-20: The Equivalence Harness](05-20-equivalence-harness.md)

### Mathematical Physics (3D Geometry)
* [07-01: Code Complexity](07-01-code-complexity.md)
* [07-02: Stars Size](07-02-stars-size.md)
* [07-03: Stars Pulse Rate](07-03-stars-pulse-rate.md)
* [07-04: Stars Shape](07-04-stars-shape.md)
* [07-05: Satellite Unit](07-05-satellite-unit.md)
* [07-06: Satellite Orbital Distance](07-06-satellite-orbital-distance.md)
* [07-07: Number of Satellites](07-07-number-of-satellites.md)
* [07-08: Relative Positioning (Phyllotaxis)](07-08-relative-positioning.md)
* [07-09: Node Size](07-09-node-size.md)
* [07-10: Planetary Rings (Dependencies)](07-10-planetary-rings.md)
* [07-11: Sequence Affinity](07-11-sequence-affinity.md)
* [07-12: Miscellaneous Equations](07-12-misc-equations.md)

### Mathematical Physics (Structural Surface Profile)
*Formerly "Risk Exposures." These 13 per-file vectors measure structural **surface area and activity**, not defect probability — the temporal-crucible validation ([#2982](https://github.com/squid-protocol/gitgalaxy/issues/2982)) found they do not predict defects, so the `risk_` framing was retired ([#2991](https://github.com/squid-protocol/gitgalaxy/issues/2991)). Full reference and evidence: [vectors.md](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md).*
* [08-01: Methodology](08-01-methodology.md)
* [08-02: Sub Equations](08-02-sub-equations.md)
* [08-03: Transforming Regex Counts](08-03-transforming-regex-counts.md)
* [08-04: Ownership Entropy](08-04-ownership-entropy.md)
* [08-05: Cognitive Load](08-05-cognitive-load.md)
* [08-06: Deep Churn](08-06-deep-churn.md)
* [08-07: Structural Fortification](08-07-structural-fortification.md)
* [08-08: Technical Debt](08-08-technical-debt.md)
* [08-09: Documentation Risk](08-09-documentation-risk.md)
* [08-10: File Stability](08-10-file-stability.md)
* [08-11: Test Coverage](08-11-test-coverage.md)
* [08-12: Civil War (Layout Unity)](08-12-civil-war.md)
* [08-13: Graveyard Detector](08-13-graveyard-detector.md)
* [08-14: API Exposure](08-14-api-exposure.md)
* [08-15: Concurrency Exposure](08-15-concurrency-exposure.md)
* [08-16: State Flux Exposure](08-16-state-flux-exposure.md)
* [08-18: Specification Alignment](08-18-specification-alignment.md)
* [08-19: Obscured Payload Exposure](08-19-obscured-payload-exposure.md)
* [08-21: Injection Surface Exposure](08-21-injection-surface-exposure.md)
* [08-22: Memory Corruption Exposure](08-22-memory-corruption-exposure.md)
* [08-23: Hardcoded Secrets Exposure](08-23-hardcoded-secrets-exposure.md)
* [08-24: Reach Sensor](08-24-reach-sensor.md)
* [08-25: Library Surface](08-25-library-surface.md)
* [08-26: Change Report](08-26-change-report.md)
* [08-27: Activity Sensor](08-27-activity-sensor.md)
* [08-28: Blast Radius of a Change](08-28-blast-radius.md)
* [08-29: Repair Radius](08-29-repair-radius.md)
* [08-30: Call Neighbourhood](08-30-call-neighbourhood.md)
* [08-31: Evolution Report](08-31-evolution-report.md)
* [08-32: Evolution Report — Where the Work Goes](08-32-evolution-work.md)
* [08-33: Evolution Report — Sweeps](08-33-evolution-sweeps.md)
* [08-34: Evolution Report — Repairs](08-34-evolution-repairs.md)
* [08-35: Evolution Report — Repeat Spots](08-35-evolution-repeat-spots.md)
* [08-36: Evolution Report — Which Changes Get Repaired](08-36-evolution-which-changes.md)
* [08-37: Evolution Report — How Far to Trust It](08-37-evolution-label-quality.md)
* [08-38: Evolution Report — Growth](08-38-evolution-growth.md)
* [08-39: Evolution Report — Function Lifetimes](08-39-evolution-lifetimes.md)
* [08-40: Evolution Report — Comments](08-40-evolution-comments.md)
* [08-41: Evolution Report — Kinds of Functions](08-41-evolution-function-types.md)
* [08-42: Evolution Report — Self-Check](08-42-evolution-self-check.md)
* [08-43: Evolution Report — Where It Stands Now](08-43-evolution-stands-now.md)
* [08-44: Evolution Report — Pace-of-Growth Stage Label](08-44-evolution-stage.md)

### 🗄️ The Cookbook (Applied Use Cases)
* [Audit Local AI Models](cookbook/audit-local-ai-models.md)
* [Continuous Delta Monitoring](cookbook/continuous-delta-monitoring.md)
* [Cross-Cultural M&A Technical Due Diligence](cookbook/Cross-Cultural-M&A-Technical-Due-Diligence.md)
* [Deploy Vault Sentinel](cookbook/deploy-vault-sentinel.md)
* [Detect Architectural Drift](cookbook/detect-architectural-drift.md)
* [Detect Binary Anomalies](cookbook/detect-binary-anomalies.md)
* [Enforce Import Policy Gate](cookbook/enforce-import-policy-gate.md)
* [Generate LLM Architecture Briefs](cookbook/generate-llm-architecture-briefs.md)
* [Generate a Verified SBOM](cookbook/generate-zero-trust-sbom.md)
* [Hunt PII Leaks](cookbook/hunt-pii-leaks.md)
* [Hunt Shadow APIs](cookbook/hunt-shadow-apis.md)
* [Prevent Agentic RCE](cookbook/prevent-agentic-rce.md)
* [Sandbox Autonomous Agents](cookbook/sandbox-autonomous-agents.md)
* [Scaffold Spring Boot](cookbook/scaffold-spring-boot.md)

#### Legacy Modernization Cookbooks
* [Map Legacy COBOL Monoliths](cookbook/map-cobol-monoliths.md)
* [COBOL Microservice Slicing](cookbook/cobol-microservice-slicing.md)
* [Creating DAG from COBOL Files](cookbook/creating-dag-from-cobol-files.md)
* [Creating JCL from COBOL Files](cookbook/creating-jcl-from-cobol-files.md)
* [Creating Schema from COBOL Files](cookbook/creating-schema-from-cobol-files.md)
* [Identifying Dead Code in COBOL](cookbook/identifying-dead-code-in-cobol.md)
* [Prove Dead Code Logs](cookbook/prove-dead-code-logs.md)
* [COBOL Equivalence Testing](cookbook/cobol-equivalence-testing.md)
* [Unpacking ETL from CBL Files](cookbook/unpacking-etl-from-cbl-files.md)
* [COBOL to Java: Automated Spring Boot Build System](cookbook/cobol-to-java-automated-spring-boot-build-system.md)
* [COBOL to Java: Mainframe Data Serialization Forge](cookbook/cobol-to-java-mainframe-data-serialization-forge.md)
* [COBOL COMP-3 to Java BigDecimal](cookbook/cobol-comp-3-to-java-bigdecimal.md)
* [COBOL REDEFINES to Java](cookbook/cobol-redefines-to-java.md)
* [EBCDIC to Java: Picking the Right Code Page](cookbook/ebcdic-code-page-in-java.md)
* [CICS COMMAREA to Java](cookbook/cics-commarea-to-java.md)
* [CICS BMS Map to Java](cookbook/cics-bms-map-to-java.md)
* [COBOL to Java: REST API Generation](cookbook/cobol-to-java-REST-API-generation.md)
* [COBOL to Java: Spring Boot Entity Forge](cookbook/cobol-to-java-spring-boot-entity-forge.md)
* [COBOL to Java: Spring Boot Service Forge](cookbook/cobol-to-java-spring-boot-service-forge.md)

---

## 🚀 Quickstart

**1. Install**
```bash
pip install gitgalaxy
```

**2. Scan a Repository**
Point the GalaxyScope at any local repository or ZIP archive. The engine runs entirely on your local machine—zero data is transmitted.
```bash
gitgalaxy scan /path/to/your/local/repo
```

**3. View the Galaxy**
GitGalaxy offers two ways to visualize your 3D architecture. Both read the `_galaxy_gpu.json` file the scan wrote; neither needs your source code.
* **The Web Viewer (Frictionless):** Drag and drop your generated `_galaxy_gpu.json` file directly into [GitGalaxy.io](https://gitgalaxy.io). All rendering and scanning happens entirely in your browser's local memory.
* **The Local Server (Enterprise & Offline):** For teams operating under strict compliance rules, GitGalaxy includes a 100% static, zero-telemetry local viewer called the Airgap Observatory.

---

## 🔒 Privacy and Local Processing

The scanner (`gitgalaxy scan`) and the analysis tools run locally and make no network calls: **a scan does not send your code anywhere.**

* **No data transmission from the scanner:** a scan does not send source code to any API, cloud database or LLM service.
* **One opt-in exception:** the COBOL-to-Java port runner (`gitgalaxy/tools/cobol_to_java/port_runner.py`) sends prompts built from your source to the model endpoint you choose with `--backend openai` (any OpenAI-compatible URL) or `--backend anthropic`, and `--backend command` hands them to a command you supply, which may call a model. It only does so when you run it with one of those backends; its `det` backend is deterministic and makes no network call.
* **Air-gap use:** the scanner and the other tools run without network access; the port runner's model backends need whatever endpoint you point them at.
* **What is written to disk:** a `.zip` target is extracted to an on-disk temporary directory (`tempfile.mkdtemp`), which is deleted when the scan ends, including on failure. Scan outputs go where you direct them, and by default a scan also writes a dependency-audit cache to `<target>/.gitgalaxy/dependency_cache.db` (`--no-dependency-cache` turns it off).

<br><br>

---

### 🌌 Powered by the blAST Engine

This documentation is part of the [GitGalaxy Ecosystem](https://github.com/squid-protocol/gitgalaxy), an AST-free, LLM-free heuristic knowledge graph engine.

* 🪐 **[Explore the GitHub Repository](https://github.com/squid-protocol/gitgalaxy)** for code, tools, and updates.
* 🔭 **[Visualize your own repository at GitGalaxy.io](https://gitgalaxy.io/)** using our interactive 3D WebGPU dashboard.