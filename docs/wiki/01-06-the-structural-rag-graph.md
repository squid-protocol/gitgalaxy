---
description: "Standard Retrieval-Augmented Generation (RAG) for codebases is fundamentally blind."
---
# The Structural RAG Graph (Mapping the Magnitude)

> **The Flaw in Modern RAG**
>
> Standard Retrieval-Augmented Generation (RAG) for codebases is fundamentally blind. When you feed a repository into a standard AI tool, the embedding engine slices the text arbitrarily—usually by token count (e.g., every 500 tokens). It rips functions in half, separates decorators from their classes, and destroys the architectural context.
>
> The GalaxyScope engine rejects arbitrary token slicing. By leveraging the AST-free **blAST Engine**, we chunk the codebase biologically. We parse the repository at the exact boundaries of its structural logic, extracting a 97-signal structural vector per function, and rolling them up into a massive, highly relational Knowledge Graph.
>
> We don't just feed text to an AI; we give it a multi-dimensional, queryable map of the physical universe across all 79 languages in the registry (as of 2026-11-04).

## The Tree-sitter Trap: Why We Abandoned ASTs

The industry standard relies on Large Language Models (LLMs) or Abstract Syntax Trees (ASTs) like Tree-sitter. We use neither. 

ASTs were built to feed compilers, not to generate macroscopic architectural graphs. People are using a microscope to look at the stars. It is the wrong tool for the job.

By using our AST-free physics engine, we build import and call graphs without a compiler. They are not as complete as an AST's: where call resolution is measured (3 languages), a call link, when made, is 93.2-99.9% precise, but recall is 44-57%, so function-level fan-in is a lower bound; the import graph is measured in 20 of 59 languages. See [`docs/graph_accuracy.md`](../graph_accuracy.md).

**What an AST physically cannot give you:**
* **Repo-scale perspective.** ASTs get lost in the weeds. We see the galaxy.
* **Simultaneous polyglot analysis.** ASTs require a different parser for every language. We map all 76 recognized languages (as of 2026-11-04) in a single pass.
* **Compilation-free execution.** ASTs break if a dependency is missing. We don't care if it compiles.
* **Hyper-velocity.** ASTs take hours to build trees. Our throughput varies by repository, from tens of thousands to ~100k LOC/s in single runs ([source](../../README.md#every-size-in-seconds)).
* **Human intent.** ASTs throw comments in the trash. We analyze "ghost mass" to capture developer context.
* **Graceful degradation.** ASTs panic on syntax errors. We keep mapping broken and legacy code, with lower accuracy where the syntax is broken.
* **Ecosystem awareness.** ASTs ignore YAML, JSON, and configs. We map the entire infrastructure. 

**The GitGalaxy Advantage:** We don't build rigid syntax trees. We hunt universal structural patterns. Maximum speed. Zero compilation. Full architectural reality.

## 1. Structural Chunking (The Satellite)

Instead of slicing by lines of code, the engine uses the `func_start` optical sensors to identify the exact boundaries of executable logic. Every method, function, and subroutine becomes a discrete "Satellite."

For every single Satellite, the engine extracts a **98-signal vector** of pure architectural DNA based on our [Taxonomical Equivalence Map](./03-03-claim-3-taxonomy-map.md). 

For a single function, the database records:
* **The Raw Geometry:** Big-O Branching complexity, argument counts, total lines of code.
* **The Physics:** `io` (Disk/Network boundaries), `flux` (State mutation), `concurrency` (Threads/Async).
* **The Risks:** `danger` (Destructive OS commands), `bailout_hits` (Error Exits: raise/throw/abort), `safety_neg` (Unsafe Constructs: sprintf/strcpy/void*/any).
* **The Telemetry:** `print_hits` vs `telemetry` (Amateur prints vs Professional logging).

## 2. The Holographic Hierarchy (The Roll-Up)

Because the data is captured deterministically at the lowest level of executable logic, the GalaxyScope naturally rolls this telemetry upward. The exact same signal-vector physics apply at every magnitude of the architecture.

1. **Satellites (Functions / Methods):** The smallest unit of executable logic. We know exactly which function contains a hardcoded secret or a nested loop.
2. **Entities (Classes / Structs / Interfaces):** Satellites are rolled up into their parent Entities. We know which Class is generating the most state mutation (`flux`) or carrying the heaviest cognitive load.
3. **Stars (Files):** Entities are rolled up into Files. We cross-reference the aggregated physics against the [Dependency Radar](./02-01-pipeline-overview.md) to calculate the file's exact Blast Radius, PageRank, and network centrality.
4. **Constellations (Folders / Modules):** Stars are rolled up into directories. We can show which neighborhood of the repository concentrates the most technical-debt markers, or which module is acting as a monolithic choke point.
5. **The Galaxy (The Repository):** Constellations are rolled up to provide the ultimate global metrics. A single snapshot of the entire systemic health, ecosystem dominance, and ML-inferred security posture.

*From 1 RAG paradigm, you get 5 scales of architectural resolution.*

## 3. The Queryable Knowledge Graph

This magnitude of data is useless if it is trapped in abstract embeddings or heavy graph databases (like Neo4j) that AI agents struggle to query.

As the pipeline concludes, the [SQLite Record Keeper](./02-21-record-keeper.md) serializes this massive web of relationships into a highly normalized, portable relational database. 

This transforms the codebase into a strict **Code Knowledge Graph**. 

Because LLMs are trained on billions of lines of SQL, they natively understand how to navigate this structure. An Autonomous AI Agent doesn't need to guess where a vulnerability is hiding in a 10,000-file repository. It can simply query the database:

```sql
-- "Find all highly-centralized files handling network I/O 
-- that contain destructive logic bombs and lack test coverage."

SELECT s.file_name, s.pagerank, s.risk_danger
FROM stars s
INNER JOIN dna_hits d ON s.star_id = d.star_id
WHERE s.pagerank > 1.5 
  AND d.io > 0 
  AND d.danger > 0 
  AND d.test = 0;
```

## 4. The Ultimate Context Window

By vectorizing the entire architecture into a deterministic database of exact regex hit counts, physical mass, and structural surface vectors, GitGalaxy provides a profound capability: **Omniscience without Compilation.**

Whether you are scanning a 50-year-old COBOL banking monolith, a modern Rust microservice, or a scattered TypeScript monorepo, the engine standardizes the output. Agents, security teams, and architects receive the exact same multi-dimensional, queryable blueprint of reality.

<br><br>

---

### 🌌 Powered by the blAST Engine

This documentation is part of the [GitGalaxy Ecosystem](https://github.com/squid-protocol/gitgalaxy), an AST-free, compilation-free heuristic knowledge graph engine.

* 📖 **[Previous: The Legacy Bridge](./01-04-the-legacy-bridge.md)**
* 📖 **[Next: Pipeline Overview](./02-01-pipeline-overview.md)**
* 🪐 **[Explore the GitHub Repository](https://github.com/squid-protocol/gitgalaxy)** for code, tools, and updates.
* 🔭 **[Visualize your own repository at GitGalaxy.io](https://gitgalaxy.io/)** using our interactive 3D WebGPU dashboard.

---

**[⬅️ Back to Master Index](index.md)**
