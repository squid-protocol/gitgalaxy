---
description: "The software industry has heavily adopted the SBOM (Software Bill of Materials)."
---
# 01-07: The SHBOM Standard (Structural Health Bill of Materials)

> **The Illusion of the SBOM**
> 
> The software industry has heavily adopted the SBOM (Software Bill of Materials). Driven by executive orders and cybersecurity mandates, enterprises are rushing to generate manifests of their open-source dependencies. 
>
> But an SBOM is just an ingredient list. An SBOM tells you that a building was constructed using steel, glass, and concrete. It does not tell you that the steel is rusting, the concrete is fracturing under extreme cognitive load, or that a single load-bearing pillar represents a catastrophic single point of failure.
>
> Knowing *what* is in your software does not mean you know the *health* of your software.

GitGalaxy introduces a new enterprise standard: the **SHBOM (Structural Health Bill of Materials)**. 

The SHBOM is a deterministic, point-in-time snapshot of what the engine measured in a repository: counts, risk scores and a dependency graph, produced by static analysis. The scores are heuristics. They are a place to start a review, not a proof of quality, safety or security.

---

## 1. What is the SHBOM?

While a standard SBOM outputs a JSON list of packages and versions, the GitGalaxy SHBOM (exported via the `AuditRecorder` and the SQLite `RecordKeeper`) records structural measurements and risk scores for the repository's own code.

A generated SHBOM records:
* **Structural Liabilities:** Technical Debt, Cognitive Load and State Flux scores across the codebase.
* **Network Topology:** Blast Radius (PageRank) and Choke Points (Betweenness Centrality) per file, computed from the import graph the engine resolved.
* **Threat Surfaces:** Pattern-based security signals and risk scores. No detection rate has been measured, so a file with no hits is not shown to be safe. See [known blind spots](../known_blind_spots.md).
* **Installed-package check:** The CycloneDX SBOM (`*_sbom.json`, written by `SbomRecorder`) lists the dependencies declared in the manifests the scan reads and looks for each one on disk. This is a limited pattern check, not verification of a package:
  * A package that is not found is marked `UNVERIFIED_MISSING_ON_DISK`.
  * In a package that is found, only `.js`, `.ts`, `.py`, `.php` and `.rs` files are read, and only the first 8,192 bytes of each. `SPOOF_DETECTED` means one of them held a high-entropy string literal, or the engine's language identification reported a conflicting identity (for example, an extension that contradicts the shebang line).
  * With the dependency cache (the default), each run reads at most 25 not-yet-cached files per package (`--dependency-scan-budget`, `--full-dependency-scan`); a package with files still unread is marked `PARTIALLY_VERIFIED`. Without the cache, only a sample of at most 5 files per directory is read.
  * `VERIFIED_SAFE` means only that nothing matched in what was read. Nothing is compared with a registry hash or signature, binaries and other file types are not read, and no detection rate has been measured.

## 2. The Enterprise Justification (The "Why")

Why would an enterprise want this? Because architectural rot is a financial liability, and repeatable measurements help to discuss it.

### A. M&A Technical Due Diligence
When a corporation acquires a software company, it also acquires its technical debt. Traditional due diligence relies on developer interviews and high-level architecture reviews. An acquiring firm can run the engine over the target repository and get a map of scored hotspots, key-person dependencies (Silo Risk, from git history) and coupling, as input to that review.

### B. Air-Gapped Security Compliance
Security and compliance audits (like SOC2) ask for evidence of a secure development lifecycle. Dated SHBOMs can be kept as one such record; GitGalaxy does not sign them or make them immutable, and it does not certify compliance. Because GitGalaxy parses code without executing it, teams can scan classified or broken legacy codebases in air-gapped environments.

### C. Autonomous AI Readiness Assessment
Autonomous AI agents that refactor code can do badly when files are too large for their context or state mutation is highly coupled.
With `--ai-guardrails` (off by default), the DevAgent Firewall flags files by thresholds on size, coupling and similar measurements, for example as a hallucination zone or as needing a Human-in-the-Loop (HITL). A file without a flag has not been shown safe for an agent to modify.

## 3. A Deterministic Ledger of Reality

Codebases are living organisms; they decay over time. 

By running GitGalaxy in a CI/CD pipeline you get a series of SHBOMs, and can compare the scores over time, for example before and after a refactoring effort.

The SHBOM turns part of the architecture discussion into numbers that can be compared and questioned.

<br><br>

---

### 🌌 Powered by the blAST Engine

This documentation is part of the [GitGalaxy Ecosystem](https://github.com/squid-protocol/gitgalaxy), an AST-free, LLM-free heuristic knowledge graph engine.

* 📖 **[Previous: The Structural RAG Graph](./01-06-the-structural-rag-graph.md)**
* 📖 **[Next: Autonomous AI Guardrails](./01-08-autonomous-ai-guardrails.md)**
* 🪐 **[Explore the GitHub Repository](https://github.com/squid-protocol/gitgalaxy)** for code, tools, and updates.
* 🔭 **[Visualize your own repository at GitGalaxy.io](https://gitgalaxy.io/)** using our interactive 3D WebGPU dashboard.

---

**[⬅️ Back to Master Index](index.md)**
