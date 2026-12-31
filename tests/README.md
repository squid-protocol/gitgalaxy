# GitGalaxy Test Suite

[GitGalaxy](../README.md) / **tests**

This folder holds the tests for the GitGalaxy engine, the mainframe pipeline and the COBOL-to-Java proofs.

A regex parser with no AST can fail silently in two ways. It can match the wrong thing, or it can match
pathologically slowly (ReDoS, catastrophic backtracking). The suite checks both for every rule the engine ships.

The test count is whatever `python -m pytest tests/ --collect-only -q` prints. The language and pattern counts are read
off `LANGUAGE_DEFINITIONS` in `gitgalaxy/standards/language_standards/` and are not written here.

## In this folder

| Folder | What it holds |
|---|---|
| [`core_engine/`](core_engine/README.md) | The parsing pipeline, the scoring math, the license gate and the scan timeout |
| [`extraction/`](extraction/README.md) | Function, class, argument and import extraction, with one pair of test files per language |
| [`security_auditing/`](security_auditing/README.md) | The security, audit and dependency sensors |
| [`tools_recorders/`](tools_recorders/README.md) | The output layer: recorders, code generators and the master-DB tables |
| [`cobol_mainframe/`](cobol_mainframe/README.md) | The mainframe readers and the COBOL-to-Java pipeline; its answer keys are in [`answer_key/`](cobol_mainframe/answer_key/README.md) |
| [`equivalence/`](equivalence) | The proof cases, one folder each; the CardDemo job-flow case has [its own page](equivalence/jcl/carddemo/README.md) |
| [`java_targets/`](java_targets/README.md) | Hand-written Java-like targets for the translator (#10822), each proved against its equivalence case |
| [`graph_shapes/`](graph_shapes/README.md) | Numbered import and call shapes, each a small fixture with the edges it should produce |
| [`doom_rosetta/`](doom_rosetta/README.md) | The manifest and pytest gate for the zero-drift check over pinned DOOM ports |
| [`tools/`](tools) | The repository's own tooling (audit gates, baselines, comparison harnesses) |
| [`tools/doom_speedrun/`](tools/doom_speedrun/README.md) | The harness that clones, scans and scores the DOOM ports |
| [`tools/referees/`](tools/referees/README.md) | Independent open-source COBOL parsers scored against the engine and the answer keys |
| `cics_crucible/` | The [CICS crucible](../docs/language_status/cics_crucible.md): small CICS applications built around known migration traps, held by a ratchet |
| `cultural_gauntlet/`, `unicode_gauntlet/` | National characters, code pages and cultural conventions (decimal comma, calendars) through the engine and the generated Java |

Root audit gates sit beside these folders. `ruff_audit.py`, `mypy_audit.py`, `signal_contract_audit.py` and
`dead_key_audit.py` are baseline-gated and run by `tests/tools/audit_check.py`. `test_source_reads.py` checks that no
tool decodes an estate's bytes lossily (#3813). `cluster_audit.py` (#11612) is baseline-gated the same way and run
by Evidence Refresh: it flags a new recurring open-survivor shape (`survivor_attack.py clusters --json`).
`tools/cluster_catalog.py` (#11660) gives each recurring shape a durable `[c:xxxxxxxx]` id with its open and accounted
survivors, cases, estates and status; Evidence Refresh publishes the catalog to the `generated` branch.
`tools/cluster_worklist.py` dry-runs the facts pass per cell (settled today or needs a fix) and ranks the cells;
it states no verdict, and the list is `docs/language_status/cluster_worklist.md`.
`tools/mutant_file_report.py` (#11660) lays out each program's mutants, survivors, statements and lines as one table;
Evidence Refresh publishes it to the `generated` branch.
`tools/l5_eta.py` (#11660) estimates the PRs and days to L5 from the open survivors and the yield of merged PRs,
and prints its assumptions. Evidence Refresh writes it to the `cluster-audit` job summary each run.

## Index

A sample of each suite. Each folder's README has the full list.

### 1. `core_engine/`

| Test | What it checks |
|---|---|
| `test_language_standards_strict.py` | Every regex in `LANGUAGE_DEFINITIONS` compiles, the ReDoS harness's self-tests pass, and one parametrized cross-language test holds (#713). The per-language tests live in `extraction/languages/`. |
| `test_detector.py` | Nested functions and nested classes become their own nodes without truncating the enclosing scope. The ReDoS line-length limiter holds. |
| `test_signal_processor.py` | The scoring math survives zero-signal input without dividing by zero, clamps overflow at high densities, and normalizes git-history time signals. |
| `test_licensing.py` | The license gate. A key is verified offline by RSA signature over a SHA-256 digest, then checked for expiry. No key prints the terms, a valid key prints nothing, and an expired or unverifiable key gets a plain message. Nothing waits. |
| `test_chronometer_timeout.py` | The hard scan timeout. A hanging Git stream gets a `SIGKILL`, its pipes are flushed and its file descriptors are closed. |

### 2. `extraction/`

Parametrized matrices in three tiers. **Valid** asks whether a rule matches real, idiomatic code. **Invalid** asks
whether it rejects the documented lookalike. **Pathological** asks whether it survives malformed input without hanging.

`extraction/languages/` holds one `test_<lang>.py` per language for the four extraction gauntlets, plus one
`test_<lang>_strict.py` per language that defines structural signatures. Pure data formats (`json`, `xml`, `csv`) get
no strict file. The `_strict` suffix keeps the two sets of basenames apart, since this repo has no `tests/__init__.py`.
Each strict file applies one template per signature.

1. **Positive match.** The rule fires on a realistic snippet of its documented, included construct.
2. **Negative match.** The rule does not fire on the documented excluded construct.
3. **Cross-rule ambiguity.** Where two signatures share a token (C#'s `event ... += handler` fires both `events` and
   `listeners`), the test asserts the overlap is intentional and named.
4. **ReDoS immunity.** Every rule with an unbounded-looking quantifier is timed on 2,000 to 100,000+ characters of
   adversarial input in a kill-switched subprocess (`assert_redos_immune`). A geometric sweep
   (`tests/extraction/tools/sweep_redos_scaling.py`) checks that scaling stays linear.

The template dates from [epic #518](https://github.com/squid-protocol/gitgalaxy/issues/518) and was deepened under
[epic #1071](https://github.com/squid-protocol/gitgalaxy/issues/1071). Both epics found and fixed regex bugs that no
earlier test had caught. The recurring bug classes are the 16 numbered engine rules in
[`how_to_add_a_language.md`](../gitgalaxy/standards/how_to_add_a_language.md), the spec these tests are written against.

| Test | What it checks |
|---|---|
| `test_function_extraction.py` | Function names, past long attribute chains, explicit return types and C++ macro noise |
| `test_class_extraction.py` | Class names, past inheritance chains, generics and visibility modifiers |
| `test_args_extraction.py` | Large parameter blocks and multi-line lambda closures, with no ReDoS from nested parentheses |
| `test_dependency_extraction.py` | The file path in an import statement, past aliases and destructuring syntax |

### 3. `security_auditing/`

The sensors read source text and file bytes. They never execute the target code.

| Test | What it checks |
|---|---|
| `test_dev_agent_firewall.py` | AI-agent guardrails: files too large and complex for an agent's context budget, human-in-the-loop gates on high-risk files, and mutations to files with low test coverage |
| `test_vault_sentinel.py` | The secrets scanner's two stages, a file-name denylist match and a regex content scan. Either one fails the run. There is no entropy check. The lens is mocked here; `test_vault_sentinel_control.py` runs the real detector. |
| `test_binary_anomaly_detector.py` | Binary inspection: magic-byte mismatches (an executable named `.jpg`) and high-entropy payloads |
| `test_network_risk_sensor.py` | The dependency-graph math (PageRank, betweenness centrality), including import cycles |
| `test_redos_poison.py` | Every production rule pattern against classic ReDoS payloads, in a pool of up to 8 worker processes |

### 4. `cobol_mainframe/`

The mainframe extraction tools and the COBOL-to-Java pipeline: the generated project, the porting tickets and loop,
and the equivalence proofs (550 test files as of 2026-12-06).

| Test | What it checks |
|---|---|
| `test_cobol_etl_unpacker.py` | EBCDIC string translation and `COMP-3` packed-decimal decoding |
| `test_cobol_dag_architect.py` | Topological sorts and dead-branch pruning of the execution flow |
| `test_cobol_jcl_auditor.py`, `test_cobol_jcl_forge.py` | JCL parsing and least-privilege JCL generation |
| `test_cobol_agent_task_forge.py` | The remediation tickets handed to an agent are scoped to what is in the code |
| `test_equivalence*.py`, `test_porting_loop_tooling.py`, `test_mutation_tooling.py` | A ported Java program matches its COBOL (records, SYSOUT, CICS screens, fault runs); the porting loop; mutation testing of the proofs. End-to-end proofs run with `EQUIVALENCE_E2E=1` (Docker GnuCOBOL + JDK 17). |

### 5. Golden master (the Language Crucible)

The suites above are synthetic, one hand-written snippet per rule. This check runs the whole engine on real,
unmodified source.

**[`language-crucible`](https://github.com/squid-protocol/language-crucible)** is a companion repository of ~120 real subdirectories of production code (as of 2026-11-04; its README has the live count). The code comes from open-source projects such as Godot, Roslyn, curl, Kubernetes and the Apollo 11 AGC software. It is left disconnected and uncompilable.

GitGalaxy pins that corpus to a tagged release. The pin lives in `tests/crucible_pins.toml`
(`python tests/tools/crucible_pins.py get language`), and every crucible, tri-comparison and tree-sitter-accuracy
workflow clones against it. Two fixtures are checked in, `tests/golden_master_audit/` and
`tests/golden_master_zero_dep_audit/`, one per dependency mode (full-precision and zero-dependency). Each is a
deterministic snapshot of a full scan of the corpus, stored as per-section JSON parts.

`tests/test_golden_crucible.py` re-runs `gitgalaxy scan` against a fresh clone of the pinned corpus and diffs the output
against the snapshot, field by field, down to signature counts per file. The `crucible-audit` GitHub Actions job runs
it in both modes on every non-draft pull request that touches the engine or the fixtures.

The `scan-cost` job in the same workflow (#11022) checks how long the scan takes instead of what it outputs. It scans
the crucible, a synthetic stress corpus and a synthetic 30,000-commit repository with the base engine and with the PR,
on the same runner. It fails when a file the base parsed is dropped (timeout or crash), when a file costs 3x its base
CPU, or when whole-scan CPU goes over 1.15x the base. To run it locally, use
`python tests/tools/scan_cost_gate.py prepare --out /tmp/gate`, then `run --base-engine <checkout> --head-engine .`
with `--target`/`--history-target`. When a corpus scan finds a new slow shape, add a synthetic file for it to
`make_stress`.

**A failing diff means GitGalaxy's output changed on real code.** That is a regression (fix the engine) or a
deliberate improvement (re-bless both fixtures with `python tests/tools/crucible_check.py --update --yes`). The command
regenerates each fixture in its own CI-matched venv. Never copy a fixture by hand, and never run
`update_golden_master.py` from your default shell, which updates only one fixture. `tests/tools/crucible_check.py` is
also the local equivalent of the CI job.

To bump the pin, follow [`docs/self_scan/BUMPING_THE_CRUCIBLE_PIN.md`](../docs/self_scan/BUMPING_THE_CRUCIBLE_PIN.md)
and language-crucible's own `RELEASING.md`.
