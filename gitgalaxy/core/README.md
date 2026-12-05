# GitGalaxy Core: Ingestion, Standardization, and Structural Detection

Welcome to **GitGalaxy Core**. This directory serves as the frontline of the entire analysis engine. 

Before any risk equations are calculated or machine learning models are applied in the `metrics/` or `security/` directories, raw source code must be safely ingested, sanitized, and structurally identified. The modules in this directory are responsible for exactly that: transforming a chaotic, multi-gigabyte repository on disk into a standardized, mathematical state in RAM.

## The Why: Defensive Engineering & The AST-Free Paradigm

Enterprise repositories are rarely pristine. They contain minified vendor blobs, undocumented legacy monoliths, embedded malware, and broken syntax that refuses to compile. Traditional static analysis tools attempt to build Abstract Syntax Trees (ASTs) for these files, resulting in Out-Of-Memory (OOM) crashes, infinite loops, and pipeline timeouts.

GitGalaxy operates on a different philosophy: **Visualizing functional intent over rigid syntax parsing.** We bypass ASTs entirely. Instead, this core utilizes ReDoS-proof regular expressions to extract **Structural Signatures**, averaging ~71,000 lines of code per second across a [104-repo benchmark](https://squid-protocol.github.io/gitgalaxy/03-01-claim-1-search-strategies/) (individual repos range roughly 4,500–228,000 LOC/s depending on composition and how much of the corpus is minified/generated code; figures as stated on the linked page, checked 2026-11-04). The pipeline relies on bounded defensive engineering (see the ReDoS defense breakdown below) to protect the CPU and RAM from saturation.

---

## The What: The Information Flow (Module Breakdown)

Data flows through these modules sequentially. If a file is unparsable by this engine, we deal with it gracefully, attempting to extract as much information while routing the file to the **Unparsable Artifacts** queue, preventing pipeline bottlenecks.

### 1. `aperture.py` (The Boundary Filter)
**Role:** Pre-read file filtering (no content is read until the file passes).
Information hits this filter first. It evaluates OS-level metadata (file path, extension, byte size) *before* executing any disk I/O. It actively shunts massive data dumps, neural network weights (`.safetensors`), and binary payloads masking as text files (via null-byte detection). This protects the Python memory space from immediate exhaustion.

### 1a. `source_text.py` (The Decoder, #3813)
**Role:** Every read of an estate file, decoded without losing a byte.
`read_source` tries, in order of certainty: a byte-order mark, BOM-less UTF-16, strict UTF-8, the estate's declared code page (`--source-encoding`, one codec or a `GLOB=CODEC` map), then the cp1252 / Latin-1 guesses. Nothing is dropped or replaced, and the binary gate runs on the decoded text, so a UTF-16 file is no longer "binary". Each file's codec and decode path go to `file_data.source_encoding` / `source_decode`, the audit's Artifact Identity and the LLM brief, so a guessed decode is visible. `tests/test_source_reads.py` gates the package: no `errors="ignore"|"replace"` anywhere, and no text-mode read of an estate file outside this module.

### 2. `guidestar_lens.py` (Contextual Baselines)
**Role:** Architectural Intelligence.
Rather than guessing what a file does, this module parses explicit project manifests (`package.json`, `.gitattributes`, `Cargo.toml`). If a file is defined as a roadmap anchor or test suite by the developer, GuideStar assigns an **Intent Lock**. This provides a contextual baseline that bypasses expensive heuristic guessing downstream.

### 3. `prism.py` (Payload & Surface Splitter)
**Role:** Lexical Tokenization.
This module takes the raw string data and surgically decouples it into mutually exclusive components: the **Executable Payload** (coding_stream) and the **Documentation Surface** (comment_stream). It utilizes an O(1) atomic literal shield to temporarily mask strings during the split, preventing the regex scanner from accidentally mutating URLs or string contents that mimic comment delimiters.

### 4. `detector.py` (The Structural Extractor)
**Role:** Structural Signature Identification.
This file categorizes different keyword terms into structural signature counts. It evaluates the Executable Payload to slice the code into discrete functional blocks, map intra-file invocations, and detect critical security behaviors (e.g., I/O boundaries, state mutation, RCE triggers). 
* **Fluid-State Language Switching:** Rather than failing on polyglot files, the engine dynamically swaps syntax registries mid-file. It uses scope-aware handshakes to isolate and parse embedded languages (e.g., evaluating SQL execution inside a Python string, or extracting JavaScript logic nested within HTML blocks) without losing context.
* **AST-Free Cyclomatic Complexity:** Instead of compiling an Abstract Syntax Tree, this module counts control-flow branch signatures (conditionals, loops, switches) directly from the lexical stream as a fast proxy for cyclomatic complexity, in the same linear-time pass covered by the throughput benchmark above. It does not infer algorithmic (Big-O) complexity or recursion depth from indentation shape -- an earlier heuristic that attempted this was removed after proving unreliable in practice (whitespace geometry doesn't measure algorithmic complexity, and name-occurrence recursion detection false-positived on docstrings, comments, and logging calls).

#### Proximity correlations (`spatial_correlation.py`) — the dampener/amplifier pairs

After raw counting, five signal-pair correlations look at *where* hits sit relative to each
other — within a character radius **and** (post-#346/#348) inside the same detected function —
and tally the pairings in the per-file `mitigation_telemetry`. These were previously invisible
outside the source (#2546 — the #1096 keyword-rosetta control corpus had to rediscover the flux
weighting by micro-repro), so the full set is documented here.

**A recorded count is a count (#2813, contract roadmap Phase 2 / decision D1).** The pairs
used to add their weights into the recorded counts in place, so `state_mutation` in every
recorder, golden master and corpus manifest was `raw + 2 × cascading`. They now write only
the tally; the score layer (`signal_processor.py`, the ML feature frame, the statistical
gates) reads the **weighted view** — `core.spatial_correlation.weighted_count()`, driven by
the `PROXIMITY_WEIGHTS` table — which is exactly the figure the recorded count used to carry,
so every risk score is unchanged by construction. The audit report shows the tally and the
weighted figure side by side in "6. Contextual Mitigations & Amplifications"; the
`file_data` / SARIF / SQLite / corpus numbers are the raw counts.

| Pair (targets ← context) | Radius | Telemetry key (tally) | Weighted view = raw + … |
|---|---|---|---|
| `high_risk_execution` ← `safety` | 500 | `mitigated_danger` | −1 per mitigated hit (the "Silencer Region") |
| `concurrency` ← `state_mutation` (unless `sync_locks` ≤300 away) | 150 | `amplified_race_conditions` | +5 per race-condition pairing |
| `memory_alloc` ← `cleanup` | 800 | `mitigated_memory_allocs` | −1 per alloc with a same-function cleanup |
| `memory_scraping` ← `exfiltration_camouflage` | 200 | `amplified_exfiltration` | +100 per confirmed pairing |
| `state_mutation` ← `branch` | 150 | `amplified_cascading_flux` | **+2 per cascading hit → ×3 net** (the flux weighting, #2546) |

The flux row deserves the detail: state mutated near control flow is deliberately weighted ×3
(feeding `risk_state_flux` / cognitive-load scoring), scoped per mutation to a 150-char radius
within the same function — **not** a blanket per-function toggle. Known amplifier FP: in
languages whose branch rules don't shield string literals (#2535), a branch keyword inside a
string creates phantom branch context and triples real nearby mutations in the weighted view —
that fix belongs to #2535. Semantics are pinned by
`tests/core_engine/test_spatial_correlation.py`'s flux micro-repros.

Two same-shaped adjustments live outside this table and still edit a recorded value in place:
the `rce_funnel` ×50 in `detector.py`'s `coding_analysis()` and the Active Hemorrhage
(`sec_hardcoded_secrets` +50 per leak near a telemetry sink, tallied as `amplified_leaks`) in
`galaxyscope.py`'s Phase 5.5.

### 5. `network_risk_sensor.py` (The Topology Mapper)
**Role:** Dependency Graphing.
Once files are structurally parsed, this module wires them together into a Directed Acyclic Graph (DAG) using their raw import statements. It executes PageRank mathematics to determine each file's absolute **Dependency Blast Radius**, identifies **Architectural Choke Points**, and classifies their **Ecosystem Role** (Producer vs. Consumer).

### 5a. `mainframe_boundary.py` + `invocation_resolver.py` (The Mainframe Boundary, #3200/#3201)
**Role:** The named call graph and dataset lineage, beside the dependency graph.
The counted rules say *that* a COBOL program calls out and touches files (`ipc_rpc_bridges` → `arch_ipc`, `io` → `arch_io`); they cannot say *what*. `mainframe_boundary.py` extracts the names — COBOL `CALL`, CICS `LINK`/`XCTL PROGRAM(...)`, JCL `EXEC PGM=`, and `SELECT ... ASSIGN TO <ddname>` with the `OPEN` modes actually used — reading the **prism code stream**, so a commented-out `CALL` can never draw an edge. `invocation_resolver.py` then resolves those names across the whole repository and emits the `call`/`exec` rows of `edge_data`.

Three properties worth knowing before extending either:
* **A language opts in with a top-level `boundary_extraction` declaration**, never a key inside `rules` — `language_lens.py` re.compile()s every string value in `rules` (#2806). Dialects: `cobol`, `jcl`, `csd` (the CICS transaction map, #3211-followup — `DEFINE TRANSACTION(...) PROGRAM(...)` decks plus the `EXEC CICS RETURN/START/RUN TRANSID(...)` in-source routing), and `pli` (#3250 — `DECLARE`d structures into `record_data`, the PL/I analog of a COBOL record layout).
* **COPY libraries (#4265)**: `galaxyscope --copy-libraries FILE` declares the estate's copy libraries (library-name -> directories) and each program's SYSLIB search order (`copy_libraries.py`). A COPY then resolves to the first library in the program's order that holds the member, and `COPY X IN|OF LIB` resolves to LIB only. A member found in several libraries is reported (`copy_member_collisions` in the summary), and a COPY that no library of a declared SYSLIB holds draws no edge (no fallback to a same-named program source, #4420) and is reported as `copy_member_gaps`. Both reports are persisted in `repo_data` (JSON, #4421), restored by the state rehydrator and exposed as `GalaxyIR.copy_member_collisions` / `copy_member_gaps`. The library a COPY names is kept in `file_data.import_libraries` (per member) and `record_data.copy_libraries` (per entry, parallel to `copy_members`). The COPY forms each import edge carries are kept in `edge_data.copy_libraries`, so GalaxyIR expands `COPY X` and `COPY X IN LIB` from their own members. Without the option nothing changes.
* **COPY ... REPLACING (#4265)**: each COPY's REPLACING operands are kept on the entry it follows (`record_data.copy_replacing`, a JSON list parallel to `copy_members`: null, or `[[from, to(, LEADING|TRAILING)], ...]` with pseudo-text minus its `==`). A template copybook keeps its tagged names as written (`05 :TAG:-ID`). GalaxyIR keeps such a template out of `data_items` (`EngineFile.template_records`; its entries are not data-names), and `record_layout` applies the REPLACING when it expands the COPY. Unqualified data-flow operands that only a REPLACING produces are not resolved yet.
* **DB2 `EXEC SQL DECLARE <table> TABLE (...)` (#3344)** rides the cobol and pli dialects as a fifth key, `sql_tables` (`db2_declare_table.py`): one row per column -- SQL type, length/precision, scale, NOT NULL -- inline or in a DCLGEN member, persisted as `sql_table_data`. Its own table, because SQL types have no home in `record_data`; the DCLGEN member's COBOL host structure still lands in `record_data`.
* **CICS resource operations (#3351-#3354)** ride the cobol and pli dialects as `cics_resources` (`core/cics_resources.py`): one row per `EXEC CICS` command that names a resource -- FILE I/O (READ/WRITE/REWRITE/DELETE/browse), SEND/RECEIVE MAP (+ MAPSET), WRITEQ/READQ/DELETEQ TS|TD, PUT/GET/MOVE/DELETE CONTAINER (+ CHANNEL), the CHANNEL a LINK/XCTL/START/RETURN/RUN hands on, and (#3512) WEB OPEN/CONVERSE/SEND/RECEIVE/CLOSE/READ|WRITE HTTPHEADER (qualifier CLIENT|SERVER), INVOKE SERVICE|WEBSERVICE and TRANSFORM -- with its access direction, the name resolved through its VALUE (as LINK targets are) or a single MOVEd literal, and the INTO/FROM record. One table for all eight kinds, persisted as `cics_resource_data`; joining a map to its BMS fields and producers to consumers is `galaxy_ir`'s job.
* **`bms` (#3347)** carries the screen-field channel only: `core/bms_screen_fields.py` joins HLASM column-72 continuations and emits every `DFHMSD`/`DFHMDI`/`DFHMDF` as a mapset → map → field row (POS, LENGTH, ATTRB, PICIN/PICOUT, INITIAL, OCCURS) under its own `screen_fields` key, persisted to `screen_field_data`.
* **CSD resource definitions (#3356)** ride the csd dialect (and jcl, for an inline DFHCSDUP deck) as `csd_resources`: every `DEFINE <type>(<name>)` of any type -- FILE, TDQUEUE, DB2ENTRY/DB2TRAN, MAPSET, LIBRARY, URIMAP, ... -- with its join attributes (DSNAME, DDNAME, PLAN, ENTRY, TRANSID) lifted out, persisted to `csd_resource_data`. The transaction map (`transactions`) is read off the same records and is unchanged.
* **CICS macro tables (#5120)**: the hlasm dialect reads the assembled DFHFCT / DFHPCT / DFHPPT / DFHDCT / DFHTST tables (`core/cics_macro_tables.py`) into the same `csd_resources` shape, with `source="MACRO"` and `macro_table` (DFHFCT01) provenance and the macro statement's line. Syntax is cited (IBM CICS TS for OS/390 R3 Resource Definition Guide SC33-1684-30 ch.13/16/17, CICS TS for VSE/ESA R1 Resource Definition Guide SC33-1653-05 ch.29/33 & Appendices C/E/F, CICS/VS System Programmer's Reference Manual SH20-1043-6, ES/A 4.1 Migration Guide, APAR II05097) in the module header, with the operands the manuals leave open marked ASSUMED or REFUSED: FILE (`TYPE=FILE,FILE=` and the retained `TYPE=DATASET,DATASET=`), TRANSACTION (plus `transactions` routing), PROGRAM / MAPSET / PARTITIONSET (PPT), TDQUEUE (INTRA `TRANSID`/`TRIGLEV`, EXTRA + SDSCI `RECFORM`), TSMODEL (TST). #5154 adds DFHSRT (SRT, `RECOVER=YES` codes only), DFHJCT (JOURNAL, `JFILEID=SYSTEM|nn`), DFHTCT (TERMINAL / CONNECTION, including `TYPE=GPENTRY` and `TYPE=REGION`), DFHMCT (MONITORPOINT, `TYPE=EMP`), DFHPLT (PLT, `PROGRAM=(...)` across `PROGRAM=DFHDELIM`), DSNCRCT (DB2CONN and DB2ENTRY, `TYPE=INIT|GROUP|ENTRY` with `PLANI` inheritance), DFHSIT (one SIT row, parameters in `attributes`), and the same tables as in-stream SYSIN of a JCL assembler step (`PGM=ASMA90` / `IEV90` / ..., or DFHAUPLE), joined to a separate SYSIN member by `GalaxyIR.job_macro_tables` (`status`: joined / no_tables / not_found / ambiguous, including in-stream and repository wrapper procedures, #5218); CEDA / CEMT runtime state is refused (register X62). `GalaxyIR.resource_map` merges them with the CSD decks per (type, name); `resource_conflicts` names every attribute the sources disagree on, and the resources only one source defines.
* **CICS COMMAREA contract (#3355)**: each `EXEC CICS LINK`/`XCTL`/`RETURN TRANSID` site also carries the record it passes (`COMMAREA(x)`) and its `LENGTH(...)`/`DATALENGTH(...)` as written, and each DATA DIVISION entry the `COPY` member(s) that expand right after it (`01 DFHCOMMAREA.` + `COPY INQCUST.`), bounded by the next section/FD header and the PROCEDURE DIVISION. Both are presence-keyed, so a site or entry without one keeps its pre-#3355 payload; the call graph itself is unchanged. The caller-record → callee-DFHCOMMAREA join (byte lengths, field shape) is `galaxy_ir`'s.
* **JCL symbolic parameters (#3345)** are resolved inside the jcl dialect: `SET`, in-stream PROC defaults and EXEC overrides (EXEC > PROC default > SET) substitute into each DD's `&SYM.`-built DSN where the one file determines it. The raw DSN stays in `dsn`; `dsn_resolved` + `dsn_resolution` (`literal`/`resolved`/`proc_default`/`ambiguous`/`unresolved`) ride beside it. Cross-member cataloged-PROC callers, `INCLUDE`d SETs and system symbols are marked, never guessed.
* **Resolution is by PROGRAM-ID, nearest-wins.** That is deliberately *not* `network_risk_sensor.py`'s rule: an import names a file, a called program is chosen by library concatenation order. Both share one proximity definition (`path_proximity.py`), and they disagree about what a tie means — a call picks one, an import that is still ambiguous draws nothing (#3199). The import resolver additionally disqualifies a candidate that declares a PROGRAM-ID, which is exactly the file a `CALL` wants.
* **Fact channels are a registry (#3383).** `core/fact_channels.py` holds one `FactChannel` entry per per-file table (schema, insert, restore); `record_keeper` and `state_rehydrator` iterate it. A new per-file channel adds an entry there, and `tests/core_engine/test_fact_channels.py` fails if its table is missing from `recorders/README.md` or the recipe (`how_to_add_a_fact_channel.md`). Recipe: `how_to_add_a_fact_channel.md`.
* **These edges never enter the DAG.** PageRank, popularity, blast radius and every risk score are unaffected; only `edge_data` grows, under its own `edge_kind`.

### 5b. `cics_macro_level.py` (macro-level CICS and CICS Assembler, #5121)
**Role:** Names two refusal families so such programs are refused by name, not read as broken COBOL: `macro-level CICS` (`DFHxx TYPE=` macro calls, CSA / TCA addressing, era 0) and `CICS Assembler` (HLASM written for CICS). A pure function over COBOL code lines or assembler lines, used by the det translator (`det/source.py`) and the feature inventory (`refusal_families`). It never fires on command-level `EXEC CICS`, the macro TABLES (resource definitions, `cics_macro_tables.py`) or BMS map macros. Register entry X55.

### 6. `spatial_mapper.py` (The Positioning Engine)
**Role:** 3D Geometric Resolution.
Transforms the mathematical DAG into a deterministic 3D Cartesian coordinate map for the WebGPU visualizer. It groups files into directory clusters relative to high-impact central nodes.

### 7. `state_rehydrator.py` (The Cache Manager)
**Role:** Incremental Delta Scanning.
During CI/CD pipelines, it is highly inefficient to re-parse 10,000 unchanged files for a 2-file pull request. This module extracts the previous structural state from the SQLite database and rehydrates it directly into RAM, allowing the pipeline to skip the heavy regex extraction phases for unchanged artifacts.

### 7b. `prefetch.py` (The Cold-Storage Prefetch, #3189)
**Role:** Page-cache warming for cold spinning disks.
The extraction pool dispatches largest-first and reads concurrently, which on a cold HDD costs one seek per file (illumos-gate: 425 s in `2_Disk_IO`). A daemon thread streams the scan's files in path order (`posix_fadvise(WILLNEED)`, else plain reads) ahead of the pool, capped at 70% of `MemAvailable` and a lead window past what the pool has finished. It is skipped for small scans, in-process runs and non-rotational devices. `GITGALAXY_PREFETCH=0` disables it, `=1` forces it. It only warms the cache, so output cannot change. Phase 0's stat walk is not covered.

### Module index: the rest of `core/`
Each module's header comment is its full description; the issue numbers below point at the design.

* **Function and call graph:** `call_resolver.py` (callee names to definitions, #3328), `c_pointer_calls.py` (C calls through a pointer variable stay external; functions named in file-scope initializer tables become `reference` rows, #9042), `function_graph.py` (function-level graph metrics, #3330), `function_population.py` (the one definition of "a function", #4110), `graph_engine.py` (the native CSR graph engine, #3033), `wrapper_extractor.py` / `wrapper_resolver.py` (idiom wrappers, #3313), `csharp_interpolation.py` (#6266), `template_holes.py` (JS/TS template-literal and Python f-string holes, #8161; JS/TS tagged templates read as calls of the tag, #3641), `receiver_types.py` (receiver typing from parameters, locals, constructions and fields for C++/Go/Rust/TS/JS, #8161), `return_types.py` (cross-function return types, chained call-expression receivers, and factory-call assignments), `java_arg_types.py` (Java overload choice by argument type, #8161), `overload_types.py` (its C# and Kotlin port, #8161), `cpp_ctor_forms.py` (C++ constructions as `ctor` edges, #8161), `import_renames.py` (calls through renamed imports, TS/JS/Python/Rust, #8161), `python_import_aliases.py` (Python regex_execution / thread_sleeps / io / events calls through an import-bound name, #9590 #9602), `go_bound_calls.py` (Go calls through an import alias of any package and method calls on values whose declared type is time / reflect / database/sql / sync.WaitGroup / errgroup / sync/atomic / testing / regexp / a logger, bound file-wide from struct fields and package vars; conversions to a type the file declares, #9810 #9815 #9821 #9827 #9916-#9929), `fortran_calls.py` (#5638), `det_dispatch_calls.py` (det-port `perform(a, b)` read as paragraph calls, #8151).
* **Import resolution:** `go_modules.py` (#3798), `rust_modules.py` (#4544), `package_self_reference.py` (#3789), `matlab_packages.py`, `csharp_namespaces.py`, `scheme_imports.py` (#3641), `fsharp_modules.py` (F# `open` by declared module, never by file name, #10126).
* **Ingestion and text:** `dense_source.py` (dense hand-written source vs minifier output, #7501), `model_magic.py` (model-weight header sniffing, #4138), `unicode_paths.py` (NFC/NFD path normalisation, #3815), `ebcdic_codecs.py` / `ebcdic_dbcs.py` (EBCDIC and mixed CJK code pages), `rule_prefilter.py` (required-literal prefilter, #3069), `preproc_toggles.py` (C-family preprocessor toggles, #6770), `literal_shields.py` (one string/char/regex/heredoc/comment shield per language for the `outside_literals` default: ruby, shell, perl, r, julia, lua, powershell, elixir, erlang, haskell, ocaml, fsharp, scheme, matlab; `docs/agents/literal-shield-validation.md`).
* **COBOL source:** `cobol_preprocessor.py`, `cobol_source_format.py`, `cobol_conditional.py` (`>>IF` / `>>DEFINE`, #5648), `compiler_options.py` (CBL / PROCESS cards, #3828), `special_names.py` (#3820), `relation_facts.py` (#4035), `estate_options.py` / `runtime_options.py` (estate compile and runtime options, #4704 / #4707).
* **Mainframe fact channels:** `data_moves.py` (#3452), `file_control.py` (#3455), `call_using.py` (#3454), `db2_sql_statements.py` (#3446), `dli_calls.py` (#3450), `ims_gen.py` (#3477), `mq_calls.py` (#3447), `cics_tasks.py` (#3449), `uow_handlers.py` (#3453), `bms_symbolic.py` (#3490), `hlasm_cics.py` (#3495), `jcics.py` (#3497), `web_services.py` (#3496), `job_flow.py` (#3451), `jcl_flow.py` (#4891: the run / bypass evaluator over its STEP rows, EXEC COND and IF/THEN/ELSE), `jcl_proc.py` (#8413: resolves a procedure call, symbolics / SET / overrides / JCLLIB / INCLUDE, and splices in-stream procedure steps into the flow rows), `jcl_gdg.py` (#8413: which absolute generation each GDG relative DD names and the catalog after the job), `jcl_restart.py` (#8413: JOB RESTART= answers, which steps are skipped, run or bypassed on a deferred step / procedure-step / checkpoint restart), `jcl_dataflow.py` (#8413: what each DD of a step that ran names, where `&&` temporaries are passed and deleted, DUMMY / NULLFILE, concatenation read order, SYSOUT class and OUTPUT references), `job_submits.py` (#3448), `jcl_runners.py` (#3710), `pli_calls.py` / `pli_data_moves.py` / `pli_on_units.py` (#3491).

---

## Engineering Highlights

If you are onboarding into the `core/` architecture, pay special attention to how we solve traditional static analysis scaling problems. By relying on regex/lexical heuristics rather than a compilation step, this layer avoids the OOM crashes and build failures that trip up AST-based tools on the same broken or uncompiled input.

* **Multi-Tiered ReDoS Defense Architecture (`detector.py` & `prism.py`):** Regular Expression Denial of Service (ReDoS) is a critical threat when scanning unknown or minified code. We do not rely on a single timeout guillotine. The engine utilizes a three-tiered defense:
    1. **O(1) Atomic Literal Shielding:** Temporarily masks string literals to prevent the regex engine from catastrophically backtracking on overlapping quotes.
    2. **Line-Length Limiters:** Identifies abnormally long lines (e.g., hex arrays or minified data blobs) and truncates them before regex evaluation, while perfectly preserving the mathematical Lines of Code (LOC) count.
    3. **OS-Level Interrupts:** If a malformed file still traps the engine in an evaluation loop, an OS-level interrupt (`SIGALRM`) fires after 60 seconds. It safely terminates the isolated worker process, downgrades the file to `plaintext`, and ensures the CI/CD pipeline never hangs.
* **Generated-Table Fast Lane (`generated_fastlane.py`, #3188):** A large (256 KB+) ASCII C-family file made of bare preprocessor directives (darwin-xnu's `AvailabilityInternal.h`) repeats a few line shapes thousands of times. The worker runs the real Security Lens over one line per distinct shape (digit runs normalised) instead of the whole text, and uses that scan only when it is clean; a shape the lens flags (or a file with more than 25% distinct shapes, or any non-ASCII) stays on the full lane. The detector is unchanged, so signals, scores and graph position are identical. The directive/ratio gate is a pre-filter, not the proof: the lens result on the sample is. The detector's own ~1.5 s on such a file is the remaining cost.
* **Dynamic Mid-File Language Switching (`detector.py`):** Standard parsers routinely fail or miscategorize polyglot files (e.g., SQL logic embedded within a Python string, or JavaScript nested inside HTML). Instead of failing, the engine dynamically swaps syntax registries mid-file. It uses scope-aware handshakes to isolate and correctly parse embedded languages, preserving structural context across every language in the `LANGUAGE_DEFINITIONS` registry (see [`standards/README.md`](../standards/README.md)).
* **AST-Free Cyclomatic Complexity (`detector.py`):** Compiling an Abstract Syntax Tree to determine cyclomatic nesting depth requires massive overhead. GitGalaxy bypasses this by counting control-flow branch signatures directly from the lexical stream as a fast proxy for cyclomatic complexity, in the same pass covered by the throughput benchmark cited above. This deliberately stops short of inferring algorithmic (Big-O) complexity or recursion depth from code shape -- a prior heuristic attempting that was removed for producing systematic false positives.
* **Recall vs. Exhaustiveness (By Design):** GitGalaxy optimizes for near-total structural recall at heuristic speed, not byte-for-byte AST completeness, and has two explicit, intentional boundaries. `aperture.py` excludes pathological single-file monoliths outright (30,000+ LOC, or content matching binary/minified/machine-generated-source heuristics) to protect the regex engine from catastrophic backtracking. `detector.py` caps per-file function extraction at a fixed ceiling to bound memory and CPU on extremely dense files. Both trade a small amount of recall on the long tail of pathological files for guaranteed bounded runtime across the rest of a repository.
* **Topological Call Graphs & Architectural Test Coverage (`network_risk_sensor.py`):** Recreating a granular, cross-repository function call graph using Abstract Syntax Trees (ASTs) is computational overkill for DevSecOps. ASTs require perfectly compiling code, massive memory overhead, and brittle, language-specific parsers. We bypass this bottleneck by utilizing a high-velocity topological proxy. By mapping file-level `import` statements to establish ecosystem boundaries, and extracting targeted outbound function invocations via structural signatures, we achieve the necessary precision at a fraction of the compute cost. This allows us to calculate the systemic **Dependency Blast Radius** of specific logic purely in RAM. For example, by mapping outbound calls from test files directly to their production targets, we estimate the architectural vulnerability footprint of untested modules across polyglot microservices.
* **The Repository Knowledge Graph (Core Vision):** All of these extractions culminate in a unified mathematical model of the codebase. By treating files as **Nodes** and import statements as **Edges**, we stitch together a cross-repository Knowledge Graph. We then overlay our extracted *Structural Signatures* (state mutations, I/O boundaries, RCE triggers) directly onto these nodes as properties. This provides deep, queryable clarity into how vulnerable information flows across polyglot microservices, surfacing systemic risks that isolated file scanners miss.

## The GitGalaxy Ecosystem (Powered by the blAST Engine)

GitGalaxy Core is the foundational ingestion layer of the broader **GitGalaxy Ecosystem**—a high-velocity, AST-free, LLM-free heuristic knowledge graph engine designed to extract knowledge from any repository.

Explore the ecosystem:

* **[Official Documentation](https://squid-protocol.github.io/gitgalaxy/)** — Comprehensive deep dives into the engine's mathematics, pipeline architecture, and DevSecOps integration protocols.
* **[GitGalaxy Visualizer](http://gitgalaxy.io/)** — Render your codebase's topological network locally in interactive 3D using hardware-accelerated WebGPU.
* **[The blAST Paradigm](https://squid-protocol.github.io/gitgalaxy/01-03-the-blast-paradigm/)** — The architectural thesis, academic research, and structural math that makes AST-free parsing possible at scale.
* **[Language Calibration Standards](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/how_to_add_a_language.md)** — The definitive engineering guide to extending our comparative lexical taxonomy for custom enterprise dialects.