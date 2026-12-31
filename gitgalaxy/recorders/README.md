# GitGalaxy Recorders: Telemetry & Data Serialization Engine

[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **recorders**

This folder holds the report writers: each module turns the finished scan in memory into one output file.

The recorders run last in the pipeline. They write the import graph and the per-file vectors (the Structural Surface Profile, [`docs/vectors.md`](../../docs/vectors.md)) for the 3D WebGPU visualizer, AI coding agents, CI dashboards and SQL queries.

## Memory and Format Choices

Converting a multi-dimensional graph of 50,000+ files into a portable format is a memory and I/O bottleneck. A serializer that copies the graph can run the process out of memory. The recorders avoid the copy in these ways:

### 1. Destructive RAM Eviction (Memory Management)
To process monolithic repositories on standard hardware, `gpu_recorder.py` employs a "Destructive Pivot." Instead of copying data, it systematically `.pop()`s elements from the main Orchestrator arrays to build its new schema, manually invoking Python's Garbage Collector (`gc.collect()`) at phase boundaries. This ensures the pipeline's memory footprint strictly decreases during the export phase, preventing OOM crashes.

### 2. Columnar Pivoting & Text Interning (AoS to SoA)
WebGPU and frontend rendering engines struggle with deeply nested, row-based JSON (Array of Structs). The engine structurally pivots the telemetry into flat, numerical columns (Structure of Arrays). Repetitive metadata—such as file extensions, author names, or diagnostic reasons—is minified into O(1) integer arrays using Text Interning. This reduces the network payload size and client-side RAM overhead.

### 3. Zero-Overhead Relational Mapping
`record_keeper.py` bypasses intermediate JSON/CSV dumping entirely. It maps the in-memory Python dictionaries directly into a native SQLite3 database. To prevent I/O deadlocks during massive batch inserts, it explicitly enforces `PRAGMA journal_mode = WAL;` (Write-Ahead Logging) and relaxed synchronous modes, without sacrificing relational integrity.

### 4. Token-Density Optimization for LLMs
Dumping raw telemetry into an LLM context window saturates the agent with noise and wastes tokens. `llm_recorder.py` acts as a statistical translation layer. It mathematically isolates the repository's structural dependencies (high blast radius), undocumented choke points (high centrality, zero documentation), and cascading mutations (high centrality, high state flux), generating a dense, highly opinionated Markdown brief that maximizes AI comprehension per token.

---

## The Core Pipeline (Exit Strategies)

Each file in this directory represents a specialized data exit strategy, tailored for a specific downstream consumer:

* **`gpu_recorder.py` (The Visual Payload Generator):** Generates the `_gpu.json` payload. It performs the Destructive RAM Eviction and Columnar Pivot, compressing the multi-dimensional graph into a minified manifest built strictly for high-performance WebGPU rendering engines.
* **`record_keeper.py` (The SQL Telemetry Layer):** Generates the `_master.db` artifact. A native SQLite3 recorder that captures the complete forensic state of the scan. It creates a robust, time-series schema designed for Enterprise Data Warehouse (EDW) aggregation, SQL-based security auditing, and delta-scan rehydration.
* **`sarif_recorder.py` (The Enterprise CI/CD Layer):** Generates the `_sarif.json` payload. Translates the security findings, AI AppSec guardrails, and structural risk thresholds into the industry-standard Static Analysis Results Interchange Format (SARIF 2.1.0), enabling native integration with GitHub Advanced Security and GitLab Ultimate.
* **`sbom_recorder.py` (The Supply Chain Manifest):** Generates the `_sbom.json` payload. Transforms the resolved repository dependency graph into a formalized CycloneDX 1.4 manifest. Integrates a physical on-disk audit of each declared dependency to flag locally spoofed or maliciously packed dependencies.
* **`llm_recorder.py` (The AI Context Layer):** Generates the `_llm.md` and `_graph.sqlite` artifacts. It calculates repository-wide statistical metrics (Min/Max/Mean for all 13 per-file vectors) and produces a targeted brief that grants autonomous AI agents (like Claude or Cursor) total ecosystem awareness before they write a single line of code.
* **`audit_recorder.py` (The Compliance & Forensic Layer):** Generates the `_audit.json` log. Designed for compliance, security debugging, and human review. It cryptographically binds the scan to a specific Git Commit Hash (acting as a Structural Health Bill of Materials), and maps raw integers back to descriptive, enterprise-friendly terminology.

---

## The Dependency Graph in `_master.db` (`edge_data`, #2992)

`network_risk_sensor.py` builds the file-to-file import graph every scan. Besides the per-node summaries in `file_data` (`popularity` = in-degree, `internal_dependency_links` = out-degree, `pagerank_score`, ...), `record_keeper.py` persists the edges themselves, keyed like every other snapshot table:

| column | meaning |
|---|---|
| `repo_name`, `commit_hash` | the snapshot |
| `src_file_id` → `file_data.id` | the importing file |
| `dst_file_id` → `file_data.id` | the imported file |
| `edge_kind` | `'import'` or `'fcall'` (the dependency graph: an import, or a confident function call into a file the caller does not import, #3333), or `'call'` / `'exec'` (the mainframe call graph, #3200, not in the graph). **Always filter on this.** |
| `import_statements` | resolved import captures from src to dst (repeats collapse into one row); for `'fcall'`, the calling functions |
| `entity_imports` | how many of those were the entity (`from x import y`) form |
| `weight` | the edge weight PageRank/betweenness read (1.0 per plain import, 1.5 per entity import; 1.0 for an `'fcall'` edge) |

In both modes, per file, `COUNT(*)` of rows **with `edge_kind IN ('import', 'fcall')`** and `src_file_id = f.id` equals `internal_dependency_links`, and rows with `dst_file_id = f.id` equals `popularity`. (Before #3024, zero-dependency mode counted import statements instead of distinct neighbors; for those older snapshots, reconcile with `SUM(import_statements)`. See `docs/zero_dependency_mode.md` for everything else that differs between the modes.) An edge is only recorded when both endpoints have a `file_data` row. The statistical audit can relegate a graph node to `excluded_artifacts` after the graph is built, and the edges lost that way are counted in `repo_data.network_edges_unrecorded` (NULL when the caller supplied no edge list).

```sql
-- Neighbourhood marker load: what a file's direct imports carry, beside its own load.
SELECT f.file_path, f.arch_concurrency AS own_concurrency,
       SUM(d.arch_globals + d.state_flux) AS neighbour_shared_state
FROM file_data f
JOIN edge_data e ON e.src_file_id = f.id AND e.edge_kind = 'import'
JOIN file_data d ON d.id = e.dst_file_id
WHERE f.repo_name = ? AND f.commit_hash = ?
GROUP BY f.id;

-- Per-language edge coverage: how much of the raw import surface resolves to an in-scan edge.
SELECT f.language, COUNT(*) AS files, SUM(f.import_count) AS captures,
       SUM(f.import_count > 0) AS files_with_captures,
       SUM(EXISTS (SELECT 1 FROM edge_data e WHERE e.src_file_id = f.id AND e.edge_kind = 'import')) AS files_with_edges,
       (SELECT COUNT(*) FROM edge_data e JOIN file_data s ON s.id = e.src_file_id
         WHERE e.edge_kind = 'import' AND s.language = f.language
           AND s.repo_name = f.repo_name AND s.commit_hash = f.commit_hash) AS edges
FROM file_data f
WHERE f.repo_name = ? AND f.commit_hash = ?
GROUP BY f.language ORDER BY captures DESC;
```

---

## Idiom Wrappers in `_master.db` (`wrapper_data`, epic #3313)

A literal-vocabulary rule (`debug_prints`, `panics_and_aborts`, `memory_alloc`) counts calls to a primitive by name, so a project's own helper hides every call site behind it (fortran/wrf's `wrf_error_fatal`; curl 8.18's `curlx_*` allocator macros; see `docs/known_blind_spots.md`). `wrapper_data` records those helpers as **facts**, one row per wrapper and rule, with the call sites resolved to it repo-wide. The literal signals are unchanged and no score reads this table.

| column | meaning |
|---|---|
| `file_id` → `file_data.id` | the file that DEFINES the wrapper (a macro's first definition) |
| `wrapper_name`, `kind` | the name, and `function` or `macro` (a function-like `#define`) |
| `rule` | the literal rule it hides |
| `via` | `primitive` (its body hits the rule) or `via <wrapper>` (it reaches the rule through another wrapper) |
| `call_sites`, `calling_files` | unqualified call sites resolved to it, and how many files they are in |

Scope, from measurement (`core/wrapper_resolver.py`'s header): `debug_prints`/`panics_and_aborts` are short, branchless function wrappers in every by-name language; `memory_alloc` is C/C++/Objective-C only, with function wrappers, `#define` aliases and the closure between them. Each file's raw input is `file_data.wrapper_facts` (JSON), restored on delta scans.

## The Mainframe Boundary in `_master.db` (`call_site_data`, `dataset_data`, `transaction_data`, #3200/#3201/#3211-followup)

`ipc_rpc_bridges` and `io` count *that* a COBOL program calls out and touches files. These tables carry *what*, extracted by `core/mainframe_boundary.py` off the prism code stream and resolved by `core/invocation_resolver.py`. A language opts in with a top-level `boundary_extraction` declaration (cobol, jcl, csd, pli).

`record_data` (#3246) carries COBOL DATA DIVISION items and, since #3250, PL/I `DECLARE`d structures in the same columns: `pic` is the PICTURE, `usage` the data type as written (`FIXED DEC(7,2)`, `CHAR(10) VARYING`), `section` the root's storage class (`STATIC`/`AUTOMATIC`/`BASED`/`CONTROLLED`), `redefines` the `DEFINED` base, `occurs_*` the first dimension and `occurs_depending_on` its `REFER`, `value_literal` the `INIT`. `attributes` holds a PL/I item's full attribute text (`BASED(ADDR(REC)) UNALIGNED`) and is NULL for COBOL.

`call_site_data` (#3200) carries, since #3355, `commarea` / `commarea_length` / `commarea_datalength` — a CICS LINK/XCTL/RETURN TRANSID site's `COMMAREA(x)`, `LENGTH(...)` and `DATALENGTH(...)` operands as written (NULL on every other site) — and `record_data` carries `copy_members`, the COPY member(s) that expand right after an entry. Since #4265 it also carries, parallel to `copy_members`, `copy_libraries` (the library-name of a `COPY X IN|OF LIB`, comma-separated, "" for an unqualified COPY) and `copy_replacing` (a JSON list: per COPY, null or its REPLACING operands `[[from, to(, LEADING|TRAILING)], ...]`, pseudo-text without its `==`); both are NULL when no COPY on the entry uses the phrase, and `GalaxyIR.record_layout` applies them. Both are per-file and restored on delta scans. `galaxy_ir.commarea_contracts` joins the passed record (COPY-expanded) to the callee's LINKAGE `DFHCOMMAREA` and reports length/shape mismatches as data.

`dataset_data` (#3201) carries, since #3345, `dsn_resolved` (the JCL DSN with its SET / PROC-default / EXEC-override symbols substituted, NULL unless every one resolved) and `dsn_resolution` (`literal`, `resolved`, `proc_default` — only a PROC's own defaults, a caller elsewhere may override — `ambiguous` or `unresolved`) beside the raw `dsn`; both NULL on a COBOL row. `galaxy_ir` joins lineage on the resolved name (`shared_datasets`, `dataset_flows`).

### `sql_table_data` — DB2 DECLARE TABLE / DCLGEN schemas (#3344)

One row per column of an `EXEC SQL DECLARE <table> TABLE (...)`, inline in a COBOL/PL/I program or DCLGEN-generated into a copybook/include member: `table_name` (as declared, `owner.table` whole), `table_line`, `colno` (1-based, SYSCOLUMNS.COLNO), `column_name`, `sql_type` as written (`DECIMAL`, `VARCHAR`, `TIMESTAMP WITH TIME ZONE`), `length` (length/precision, LOB K/M/G applied) and `scale` -- both NULL when the source writes none -- `nullable` (0 exactly on NOT NULL), `attributes` (the option text after the type) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans. Same-file only: a program reaches its DCLGEN member through the `EXEC SQL INCLUDE` edge.

### `sql_statement_data` — embedded SQL statements (#3446)

One row per (statement, table) of every `EXEC SQL` in a COBOL/PL/I source: `stmt_ordinal` (1-based position in the file), `verb` (`SELECT`/`INSERT`/`UPDATE`/`DELETE`/`MERGE`/`LOCK`/`DECLARE CURSOR`/`OPEN`/`FETCH`/`CLOSE`/`COMMIT`/`CALL`/...), `table_name`, `access` (`read`/`insert`/`update`/`delete`/`merge`/`lock`), `cursor_name` (declared, used, or `WHERE CURRENT OF`), `host_variables` (distinct `:NAME`s in order, comma-joined), `line_number`, `statement_text` (#3618) and `routine_name` (#5736, the `schema.proc` a `CALL` names, NULL on every other verb). A statement naming no table (cursor OPEN/FETCH/CLOSE, COMMIT, CALL) has one row with `table_name` NULL. Per-file, cascade-deleted with `file_data`, restored on delta scans; `galaxy_ir` joins it into `sql_table_access`.

### `cics_task_data` — CICS task control (#3449)

One row per RUN/START/FETCH/RETRIEVE/CANCEL/DELAY/POST/WAIT/ENQ/DEQ command (`verb`), with its `target_kind` (TRANSID or RESOURCE), `target_operand` as written, `target_name` (the literal, VALUE or single MOVEd literal, NULL otherwise), `target_resolution` (`literal`/`value`/`move`/`string`/`pattern`/`ambiguous`/`unresolved`/`expression`) and `target_candidates`, the `channel_operand`/`channel_name`, the CHILD/ANY/REQID `token` joining a spawn to its FETCH/FREE/CANCEL, `record_clause` (FROM/INTO/SET) and `record_name`, `timing` as written, the other kept options in `attributes`, and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `web_service_data` — CICS web / API services (#3496)

One row per DFHLS2WS / DFHLS2JS (provider) or DFHWS2LS / DFHJS2LS (requester) step of a web-services assistant JCL: `assistant`, `direction`, `program`, `uri`, the `request` / `response` copybook members, `interface` (PGMINT), `container`, `binding` (WSBIND), `document` (WSDL or JSON schema), `transaction_id` (the `transaction` payload key; TRANSACTION is an SQL keyword) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `wait_site_data` — Python and Go calls that wait (#12650)

> **Not tested yet.** Stored here but hidden from the audit JSON and the AI brief until the blind test passes (#12651).

One row per call that waits on something outside the program: `wait_kind` (`network`, `process`, `queue`), `construct`, `limit_source` and `line_number`. `limit_source` says what limits the wait: `own`, `passed_in`, `configured`, `library`, `unknown`, `unlimited` or `none`. Only the last two mean "no limit seen in this file". What is left out is listed at the top of `core/wait_sites.py`.

### `dispatch_role_data` — guest-or-host dispatch role evidence (#11520)

> **Unvalidated.** Stored here but hidden from the audit JSON and the AI brief: only 33 of 40 sampled rows were right (#11526).

One row per extracted dispatch-role evidence site on a code file (`role`: `host` | `delegated` | `guest`; `kind`: `event_demux_loop` | `custom_queue_drain` | `tick_step_loop` | `defined_yield_point` | `runtime_delegation` | `handler_registration` | `runtime_async`; `construct`, optional `runtime` name for delegated sites, and `line_number`). Per-file, cascade-deleted with `file_data`, restored on delta scans. Repo-level classification (`guest` / `host` / `mixed`, naming host components, delegated runtimes, and the delegation caveat) is stored in `repo_data.dispatch_role` and `repo_data.dispatch_role_summary`.

### Clock Card columns on `repo_data` (#11525)

> **Unvalidated.** The clock card and the time-blindness grade are stored here but hidden from the audit JSON and the AI brief until each passes the separation test (#11526). Do not draw conclusions from them.

Repo-level temporal profile synthesized by `core/clock_card.py` and persisted onto `repo_data`: `clock_card_rung` (`time-blind` | `time-aware` | `time-arbitrating`), `clock_card_stance` (`owns_executive` | `mixed_executive_and_delegated` | `mixed_executive` | `delegates_to_runtime` | `neither`), `clock_card_dominant_shape` (`linear` | `reactive` | `queued` | `clockwork` | `preemptive` | `none`), and `clock_card_summary` (full JSON payload including normalized `shape_mixture`, `budget`, and unscored `preference_ordering`). Also rendered in Section 4.7 of the architecture brief (`llm_recorder.py`) and emitted under `2. Global Ecosystem Summary -> Clock Card` in the Audit JSON (`audit_recorder.py`).

### Time-blindness grade columns (`#11524`)

Per-file grades (`unexposed` / `blind` / `blind (runtime defaults unread)` / `edge-aware` / `partial` / `bounded`) are persisted on `file_data.time_blindness_grade`; repo-level grade and auditable JSON summary (naming unbounded files, unbounded entry points, recognized default-deadline runtimes, exposed languages whose channels did not run, and caveats) are persisted on `repo_data.time_blindness_grade` and `repo_data.time_blindness_summary`.

### `job_submit_data` — internal-reader job submission (#3448)

One row per COBOL literal `//NAME JOB` / `//STEP EXEC` card or JCL DD routed to `SYSOUT=(x,INTRDR)`: `kind` (`JOB` / `EXEC` / `INTRDR`), `step_name`, `submit_name` (the `name` payload key), `target_kind` (`PROC` / `PGM` / `DSN`), `target` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `mq_call_data` — IBM MQ calls (#3447)

One row per `CALL 'MQxxx'`: `verb`, `direction`, `queue_operand`, `queue_name`, `queue_resolution`, `queue_candidates`, `handle`, `open_line` (its MQOPEN), `options` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `uow_handler_data` — units of work and error handling (#3453)

One row per SYNCPOINT / COMMIT / ROLLBACK, HANDLE CONDITION / ABEND / AID, explicit ABEND or RESP check: `kind`, `source` (`CICS` / `SQL`), `verb`, `condition_name` (the `condition` payload key), `target`, `target_kind`, `resp_var`, `attributes` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `file_control_data` — FILE-CONTROL SELECTs (#3455)

One row per SELECT: `select_name`, `assign_name` (the `assign` payload key), `organization`, `access_mode`, `record_key`, `alternate_keys`, `relative_key`, `file_status`, `fd_copies` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `vsam_define_data` — IDCAMS DEFINE CLUSTER / AIX / PATH (#3455)

One row per DEFINE in JCL in-stream data: `kind` (`CLUSTER` / `AIX` / `PATH`), `cluster_name` (the `name` payload key), `organization`, `key_length` / `key_offset` (KEYS), `record_avg` / `record_max` (RECORDSIZE), `related`, `unique_key`, `upgrade`, `step_name` (the `step` key) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `job_flow_data` — JCL job flow (#3451)

One row per JOB, EXEC step or DSN DD: `kind` (`JOB` / `STEP` / `DD`), `job_name`, `step_ordinal`, `step_name`, `program`, `proc_name`, `cond`, `if_cond`, `in_proc`, `dd_name`, `dsn`, `disp`, `generation`, `line_number`, and the columns healed onto older tables: `disp_normal`, `runs` / `runs_via` / `systsin_member`, `parm`, `instream`, `lrecl` / `recfm`. A healed column restores as an absent key when NULL or empty (and a baseline without it restores the same way). Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `entry_point_data` — program entry points (#3454)

One row per PROCEDURE DIVISION [USING ...] or ENTRY 'X' [USING ...]: `kind` (`PROCEDURE` / `ENTRY`), `entry_name` (the ENTRY literal), `params` (comma-joined by position, BY VALUE / CONTENT prefixed) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `dli_call_data` — IMS DL/I calls (#3450)

One row per EXEC DLI command or CALL 'CBLTDLI' / 'AIBTDLI', operands as written: `interface` (`EXEC` / `CALL`), `function` (the EXEC command; NULL on a CALL), `function_operand`, `pcb`, `io_area`, `segments`, `ssas`, `where_text`, `psb` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `ims_gen_data` — IMS PSB / DBD macros and region steps (#3477)

One row per PSBGEN / PCB / SENSEG / DBD / DATASET / SEGM / FIELD / LCHILD macro or JCL `DFSRRC00` REGION step: `kind`, `name`, `parent`, `owner`, `dbd_name`, `procopt`, `pcb_type`, `access`, `bytes`, `start_pos`, `psb_name`, `program`, `attributes` and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `copy_statement_data` — section-level COPY ... REPLACING (#4457)

One row per COPY statement that no `record_data` entry carries (after a section header or FD, or before a section's first entry): `member`, `library`, `replacing` (JSON `[[from, to(, LEADING|TRAILING)], ...]`, as in `record_data.copy_replacing`), `section`, `fd_name`, `after_ordinal` (the `record_data` ordinal of the entry above it, NULL when none) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `special_names_data` — SPECIAL-NAMES currency / decimal point (#3820)

One row per CURRENCY [SIGN] clause (`value` the currency string, `symbol` the PICTURE SYMBOL standing for it) and per DECIMAL-POINT IS COMMA (`value` COMMA), with `clause` and `line_number`. Widths are the reader's. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `compiler_options_data` — CBL / PROCESS card options (#3828)

One row per option in source order: `option` (full name, abbreviations spelled out), `value` (between its parentheses, as written), `written` (as on the card) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `scarcity_bound_data` — scarcity bounds (#11519)

> **Unvalidated.** Stored here but hidden from the audit JSON and the AI brief: only 33 of 40 sampled rows were right (#11526).

One row per temporal or concurrent resource bound in source order (Go, Java, Python, JavaScript/TypeScript, C/C++, C#, Rust, COBOL, CSD, JCL, PL/I, HLASM, AGC assembly): `bound_kind` (`pool` / `queue` / `timeout` / `retry` / `iteration` / `interval`), `construct` (the syntactic site), `literal` (the bound expression as written), `unit` (syntactically present unit, e.g. `time.Second`, `TimeUnit.SECONDS`, `Millis`, `SECONDS`, or NULL), `symbolic` (0 for a numeric literal, 1 for a symbolic constant/variable/config/env lookup) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `temporal_verb_data` — language-neutral temporal verbs (#11521)

One row per temporal or concurrency control act in source order (mapped losslessly from CICS `cics_task_data` and JCL `job_flow_data` rows, and extracted directly from Go, Python, Java, JavaScript/TypeScript, C/C++, C#, Rust, and AGC assembly; vocabulary and exclusions in `gitgalaxy/core/temporal_verbs.md`): `verb` (`defer` / `await_event` / `serialise` / `spawn_detached` / `collect` / `cancel` / `step_guard`), `source_verb` (the estate/language construct, e.g. `RUN`, `EXEC COND`, `go`, `WaitGroup.Wait`, `WAITLIST`), `target` (named entity acted upon), `token` (pairing handle linking spawn/collect or defer/cancel), `timing` (timing expression as written), `detail` (qualifier such as `acquire`/`release`, JCL condition text, or CICS attributes) and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `data_move_data` — field-level data movement (#3452)

One row per source -> target pair of a MOVE/COMPUTE/ADD/SUBTRACT/MULTIPLY/DIVIDE/STRING/UNSTRING/INITIALIZE: `verb`, `source` and `target` as written (qualifiers kept, subscripts dropped), `source_kind` (`item`/`literal`/`figurative`/`function`/`length`/`address`, NULL on INITIALIZE), `corresponding`, `source_refmod`/`target_refmod` and, since #3655, their texts `source_refmod_text`/`target_refmod_text`, and `line_number`. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `screen_field_data` — BMS screen-field layouts (#3347)

One row per `DFHMSD` (`kind` 'mapset'), `DFHMDI` ('map') and `DFHMDF` ('field') of a BMS map source, the tree in `ordinal`/`parent_ordinal`. A field has its geometry in `pos_line`/`pos_column`/`length`, its `attrb` list, `picin`/`picout`, `initial_value` (the INITIAL literal, continuations rejoined) and `occurs`; `field_name` is NULL for a screen literal (an unnamed field, which never reaches the symbolic map). Every other operand stays as written in `attributes` (`COLOR=`, `HILIGHT=`, a map's `SIZE=`, a mapset's `MODE=`/`LANG=`). A dedicated table rather than a `record_data` dialect: screen geometry and 3270 attributes have no record column, and a map is not storage.

### `cics_resource_data` — CICS resource operations (#3351-#3354)

One row per `EXEC CICS` command in a COBOL/PL/I source that names a resource. `resource_kind` is `FILE` (READ/READNEXT/READPREV/STARTBR/RESETBR/ENDBR/WRITE/REWRITE/DELETE/UNLOCK with FILE or DATASET), `MAP` (SEND/RECEIVE MAP), `QUEUE` (WRITEQ/READQ/DELETEQ with QUEUE or QNAME), `CONTAINER` (PUT/GET/MOVE/DELETE CONTAINER) or `CHANNEL` (a CHANNEL handed on by LINK/XCTL/START/RETURN/RUN); `verb` is the command and `access` its direction (`read`/`write`/`update`/`delete`/`browse`/`unlock`/`move`/`pass` -- `write` produces, `read` consumes). `name_operand` is the name as written and `resource_name` its value: the literal, the data-name's working-storage `VALUE` (same file, as LINK targets resolve), or the one literal ever `MOVE`d to it; `name_resolution` says which (`literal`/`value`/`move`), or why there is none (`ambiguous` -- the MOVEd literals are in `name_candidates` -- `unresolved`, `expression`). `qualifier_operand`/`qualifier` carry a MAP's MAPSET, a CONTAINER's CHANNEL and a CHANNEL's receiving PROGRAM/TRANSID (as written / resolved); for a QUEUE `qualifier` is `TS` or `TD`. `record_clause`/`record_name` are the INTO/FROM/SET data area, `attributes` every other option (RESP/RESP2/NOHANDLE dropped) and `line_number` the `EXEC CICS` line. One table rather than four: every kind is a verb, a direction, one name, one qualifier and one record, and consumers ask all of them the same producer/consumer question. Per-file, cascade-deleted with `file_data`, restored on delta scans.

### `transaction_data` — the CICS transaction map (#3211-followup)

The CSD `DEFINE TRANSACTION(TTTT) ... PROGRAM(PPPP)` records (a PROGRAM's `TRANSID(...)` is the remote-DPL mirror, not a route, #4503), from `.csd` decks and DFHCSDUP SYSIN inside JCL. This is the external front door: which 4-char transaction id a user submits and which program CICS routes it to — the entry points a modernizer turns into service/API boundaries.

| column | meaning |
|---|---|
| `file_id` → `file_data.id` | the `.csd`/JCL deck the definition lives in |
| `transid` | the transaction id (a name, not a file — like `dataset_data.dd_name`) |
| `program` | the PROGRAM-ID it routes to, as written |
| `dst_file_id` → `file_data.id` | the file declaring that PROGRAM-ID, or NULL for a program not in this repository |
| `group_name` / `profile` | the CSD GROUP and PROFILE attributes |

The in-source routing (`EXEC CICS RETURN/START/RUN TRANSID(...)`) rides in `call_site_data` under its own verbs; `galaxy_ir.transaction_map` joins the two. Like `dataset_data`, this is deliberately *not* an `edge_data` kind — a transaction id is not a file.

### `csd_resource_data` — every CSD resource definition (#3356)

One row per CSD `DEFINE <type>(<name>)` record of **any** resource type — FILE, MAPSET, TDQUEUE, DB2ENTRY/DB2TRAN/DB2CONN, LIBRARY, URIMAP, WEBSERVICE, PIPELINE, TCPIPSERVICE, and TRANSACTION/PROGRAM too — from the same `.csd` decks and DFHCSDUP SYSIN that feed `transaction_data`. One generic table, not new `transaction_data` columns: that table is a resolved routing map (one row per route, with `dst_file_id`), this is the deck's raw inventory (one row per DEFINE), and per-type facts are sparse. The attributes that join the online system to something else get columns; everything else stays in `attributes`.

| column | meaning |
|---|---|
| `file_id` → `file_data.id` | the `.csd`/JCL deck the DEFINE lives in |
| `resource_type` / `resource_name` / `group_name` | `FILE` / `ACCTDAT` / `CARDDEMO` |
| `dsname` | FILE / TDQUEUE `DSNAME`, LIBRARY `DSNAME01` — joins `dataset_data` |
| `ddname` | TDQUEUE `DDNAME` (a DD of the CICS region's own JCL) |
| `record_format` / `key_length` / `record_size` | FILE / TDQUEUE record shape, NULL when the DEFINE omits it |
| `queue_type` | TDQUEUE `TYPE` (`EXTRA` / `INTRA` / `INDIRECT`) |
| `plan` | DB2ENTRY / DB2CONN `PLAN` |
| `db2_entry` | DB2TRAN `ENTRY` — the DB2ENTRY carrying the plan |
| `transid` / `program` | a TRANSACTION's own id or a `TRANSID(...)`/`TRANSACTION(...)` operand; a PROGRAM's own name or a `PROGRAM(...)` operand |
| `attributes` | the record's full operand text, whitespace-folded |
| `source` / `macro_table` | #5120: `CSD` (a deck), or `MACRO` with the assembled table (`DFHFCT01`) the DFHFCT / DFHPCT / DFHPPT / DFHDCT / DFHTST statement came from; `line_number` is then the macro statement's line. A pre-#5120 row reads as `CSD`. |

Per-file, cascade-deleted with `file_data`, restored on delta scans; nothing is resolved. `galaxy_ir` joins it: `cics_file_datasets` (CICS file → dataset → the JCL bindings and batch programs of `dataset_data`, on the #3345 resolved name), `tdqueue_datasets` (extrapartition queue → dataset) and `transaction_db2_plans` (transaction → DB2TRAN/DB2ENTRY → plan). `resource_map` / `resource_conflicts` (#5120) merge the CSD and macro-table definitions of one resource and name where they disagree.

### `call_site_data` — one row per invocation site

COBOL `CALL`, CICS `LINK`/`XCTL PROGRAM(...)`, JCL `EXEC PGM=`.

| column | meaning |
|---|---|
| `src_file_id` → `file_data.id` | the calling file |
| `verb` | `CALL`, `LINK`, `XCTL`, `EXEC PGM` |
| `form` | `literal` (static, link-edited) or `identifier` (dynamic dispatch, read through the data item's `VALUE` clause) |
| `operand` | the operand as written (`WS-ABEND-PGM`) |
| `target` | the program name it denotes (`ABNDPROC`), or NULL when even the name could not be read |
| `dst_file_id` → `file_data.id` | the file declaring that PROGRAM-ID, or NULL |
| `line_number` | the source line of the verb |

The unresolved rows are the point, not a gap — they are what the refraction pipeline's `unresolved_calls` used to be, with the level of failure distinguishable:

| shape | meaning |
|---|---|
| `target IS NULL` | dynamic dispatch the engine could not follow (the `VALUE` clause lives in a copybook) |
| `target NOT NULL, dst_file_id IS NULL` | named, but external — an LE service (`CEEGMT`), a system utility (`IEFBR14`), or a module this repository does not contain |
| `dst_file_id NOT NULL` | resolved; there is a matching `edge_data` row of kind `'call'`/`'exec'` |

Resolution is by **PROGRAM-ID** (`class_data`), not by filename, and when a PROGRAM-ID is shared the **nearest** declaration wins — a different rule from the import resolver, which disqualifies any candidate declaring a PROGRAM-ID and draws nothing when its own narrowing leaves a tie (#3199). The two relations differ: a copybook is named by file, a called program is chosen by library concatenation order.

### `dataset_data` — one row per dataset boundary fact

| column | COBOL row | JCL row |
|---|---|---|
| `internal_name` | the `SELECT` file name (`CUSTOMER-FILE`) | NULL |
| `assign_name` | the `ASSIGN TO` operand as written (`UT-S-CUSTFILE`) | NULL |
| `dd_name` | that operand with its device prefix stripped (`CUSTFILE`) | the ddname |
| `access_modes` | the `OPEN` modes actually used, comma-joined (`INPUT`, `I-O,OUTPUT`) | NULL |
| `step_name` | NULL | the `EXEC` step the DD belongs to |
| `dsn` | NULL (`dsn IS NULL` identifies a COBOL row) | the dataset the DD binds |

Joining the two halves on `dd_name` is the dataset lineage:

```sql
-- "program P opens DD X for MODE; job J step S binds DD X to dataset D"
SELECT pf.file_path AS program, p.dd_name, p.access_modes,
       jf.file_path AS job, j.step_name, j.dsn AS dataset
FROM dataset_data p
JOIN file_data pf ON p.file_id = pf.id
JOIN call_site_data c ON c.dst_file_id = pf.id AND c.verb = 'EXEC PGM'
JOIN file_data jf ON c.src_file_id = jf.id
JOIN dataset_data j ON j.file_id = jf.id AND j.dd_name = p.dd_name
WHERE p.dsn IS NULL;
```

`gitgalaxy/tools/cobol_to_cobol/galaxy_ir.py` exposes both as `GalaxyIR.dataset_lineage()` and `GalaxyIR.unresolved_calls()`.

**Delta mode.** `state_rehydrator.py` restores both tables for unchanged files, the same way it restores `raw_imports` (#3220) — without that, an incremental scan would describe only the files that changed in the last commit. Resolution (`dst_file_id` / `resolved_path`) is deliberately *not* restored and is redone every scan, because a file added or deleted this commit can change what an unchanged file's `CALL` resolves to.

**What these tables are not.** The call edges are a separate `edge_kind` and are never handed to the DiGraph, so `pagerank_score`, `popularity`, `internal_dependency_links`, betweenness and every risk score are unchanged by them. There is no reachability here: an `OPEN` inside an unreachable paragraph is still extracted, because the engine has no reachability model (`docs/unreferenced_by_name_contract.md` corollary 3). FD/01 record layouts are extracted separately, as `record_data` (#3246; see above).

---

## Standard Orchestrator Output

When running the `galaxyscope.py` orchestrator without exclusive flags, the engine automatically routes the centralized RAM state through all recorders, emitting the following seven artifacts for a given target (e.g., `project-name`):

* `project-name_galaxy_gpu.json` (WebGPU UI Payload)
* `project-name_galaxy_master.db` (Relational SQL Database)
* `project-name_galaxy_sarif.json` (CI/CD Security Alerts)
* `project-name_galaxy_sbom.json` (CycloneDX Dependency Manifest)
* `project-name_galaxy_audit.json` (Human-Readable Compliance Log)
* `project-name_galaxy_llm.md` (Compressed Context Window Brief)
* `project-name_galaxy_graph.sqlite` (SQLite knowledge graph, written by `llm_recorder.py`)
