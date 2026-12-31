# Security claims inventory (2026-11-13)

Every security, malware, supply-chain and secrets claim in GitGalaxy's hand-written docs, checked against the code and
tests at `origin/main` `6dfb82682`. The point is to separate what is shown from what is only said, before any new
security work or any external claim.

Scope: README.md, SECURITY.md, github-action-readme.md, the security wiki pages (02-06, 02-20, 04-00, 04-02, 04-03,
04-04, 04-05, 08-19, 08-21, 08-23, index, CLI reference, three cookbooks), gitgalaxy/security/README.md,
gitgalaxy/tools/supply_chain_security/README.md, gitgalaxy/tools/README.md, tests/security_auditing/README.md, and the
security parts of docs/signals.md, docs/validation.md, docs/signal_coverage_verdicts.md, docs/zero_dependency_mode.md,
docs/vectors.md, docs/vector_formulas.md, docs/known_blind_spots.md and docs/readme_evidence_roadmap.md. Generated
pages (museum-of-code teardowns, per-repo agent pages, LLM reports) are out of scope.

## Tags

| Tag | Meaning |
|---|---|
| MEASURED | An effectiveness number (recall, precision, false-positive rate) from a labelled evaluation on real-world samples, with a committed script or artifact. |
| TESTED | Tests exercise the behaviour on constructed inputs (planted files, fixtures, mocks). Says the code does what it says; says nothing about how often it catches real attacks. |
| UNTESTED | The code implements it; no test exercises the claim. |
| FALSE | The code does not do what the doc says, or the feature never runs. |
| VAGUE | Unfalsifiable or marketing wording ("zero-day detection", "Zero-Trust"). Needs rewording, not testing. |

## Headline

112 claims: **5 MEASURED** (all about whether structural vectors predict defects; none about detection), **44
TESTED**, **10 UNTESTED**, **39 FALSE**, **14 VAGUE**.

These counts are as audited. Rows fixed since are retagged in place; the rows for #8429, #8431, #8432 and #8434
were re-checked on 2026-12-03, as was the alias-resolution
row (#8427) after #10061.

- **No security detector has a measured recall, precision or false-positive rate on real-world samples.** Nothing in
  this inventory is MEASURED for detection. `docs/readme_evidence_roadmap.md:36` already says "No labeled ground truth
  exists".
- **The only real-world security measurements are negative, and honest:** per-file structural risk does not predict
  CVEs or defects (temporal-crucible: security-fix structural delta +0.000, 26-signal vector AUC 0.479 vs LOC 0.531,
  nDPI TOST effect 0.000). The removed taint tracker measured about 0% precision and recall (#3101) and the API-near-SQL
  correlation about 0% precision (#3018); those two numbers live only in issues and code comments, with no committed
  artifact.
- **Most detector claims are TESTED**: the #4108 planted-probe series, the TLS-bypass tests (#6239), the sentinel and
  X-Ray control tests, pipeline pins, manifest parser. That is a good base; it is not evidence of catching malware.
- **39 claims are FALSE**, several of them about features that do not run at all (below).

## Most serious problems (fix first)

1. **(Removed 2026-11-19, #8430: research pending; kept for the record.) The malware classifier never ran.** No trained
   model ever shipped, so no install ran it and both golden masters recorded it as not run. By owner decision the
   classifier and `--fail-on-malware` were removed rather than kept as a dormant claim; the docs now say "Removed:
   research pending" (02-20, 04-00 in #8801; the rest in the #8430 doc slices). A model returns only with a labelled,
   measured evaluation (#96).
2. **(Fixed in #8595; kept for the record.) The standalone `import-policy-gate` CLI (and `tool: import-policy-gate`
   in the Action) never blocked on real input.** `run_import_gate_audit` reads `raw_imports` and `risk_vector` (`import_policy_gate.py:125,244`); the audit
   JSON stores them as `"9. Extracted Dependencies"` and `"4. Vulnerability & Risk Exposures"` and drops `risk_vector`
   (`audit_recorder.py:709,811,859`). Reproduced: strict mode with `requests` blacklisted passes with 0 unknown, 0
   threats, exit 0. Its tests feed only the old JSON shape. This repo's own CI pre-gate runs it
   (`.github/workflows/gitgalaxy.yml:92-96`). The engine-internal gate path works.
3. **(Mostly fixed under #8429; kept for the record.) Lines of 250+ characters were invisible to every engine
   security regex.** `SecurityLens._armor` still empties them for the first pass, and a second pass now reads them
   (#8603, #8615, #8622, #10017). `dead_code`, `homoglyphs` and literals over 1,024 characters stay unread, and a
   file excluded by the 500-character saturation gate is not read at all (known_blind_spots.md, "Blind spot 2").
4. **Removed features documented as live:** taint/data-flow analysis (02-06, 08-21; the SecurityLens docstrings were fixed in #8616; removed
   #3101), Obscured Payload Exposure (08-19; `_calc_obscured_payload` no longer exists, removed #1020), agentic-RCE and
   "RCE Funnels" (02-06, wiki/index.md; removed #1020/#1102).
5. **(Fixed in #8611 and #8629; kept for the record.) "Shadow patch detection" detected nothing.**
   `--shadow-patch-detected` was an unreachable manual flag with an alert claiming a hash mutation. It is now labelled
   as manual, and opt-in `--shadow-patch-base REF` does the comparison; that result reaches no report output yet.
6. **(Partly fixed in #8602; kept for the record.) The gate's documented scope was mostly fiction.** `package.json`
   is now read and its install hooks and the manifest-parser flags are counted inside a scan, the test-path skip is
   anchored to `test` / `tests` directories, and the docs were narrowed. Still true: `secrets_risk` is the only
   behavioural score gated, and `node_modules`/`venv` are not scanned. Alias resolution in a scan was fixed later, in
   #10061 (#8427), for `npm:` aliases; the standalone CLI still resolves none.

## A. Engine security lens, ML auditor, exposure pages

| Claim | Where | Tag | Evidence | Fix |
|---|---|---|---|---|
| Lens scans 13 structural threat patterns | 02-06:18; security/README.md:32 | TESTED | 13 keys in `THREAT_SIGNATURES` (`security_lens.py:309-640`); `test_security_lens.py::test_signature_gate_registry_covers_every_signature` | Keep the count; list the real keys |
| The 13 include "memory overrides, and agentic RCE paths" | 02-06:18 | FALSE | No such keys; agentic RCE removed (#1020) | List the real 13 keys |
| Detects prototype poisoning, safety bypasses, eval/dynamic execution, shadow imports, hardcoded secrets | 02-06:15,18; security/README.md:32 | TESTED | `test_security_lens.py::test_sast_vulnerability_signatures`, `test_tls_bypass_*_6239.py`, `test_global_env_mutation_probe_4108.py`, `test_stego_imports_probe_4108.py` | Add "no measured recall" |
| Multilingual secret names (`senha`, `PASSWORT`), compound and JSON-quoted keys, token formats (JWT, `github_pat_`, `glpat-`, `sk-ant-`) | security/README.md:36; signal_coverage_verdicts.md:24 | TESTED | `credential_lexicon.py`; `test_embedded_credentials_probe_4108.py`, `test_embedded_credentials_real_scan_4108.py` | Link the known misses |
| Self-propagation flags a file copying itself | security/README.md:51; signal_coverage_verdicts.md:21 | TESTED | `security_lens.py:615-645`; `test_security_lens.py::test_self_propagation_*`, `test_signal_probes_4108_slice4.py` | — |
| Unicode steganography, zero-width and homoglyph detection | 02-06:15; security/README.md:51; signal_coverage_verdicts.md:16 | TESTED | `test_hidden_text_*_4108.py`, `test_zero_coverage_signals_4108.py::test_planted_file_fires_exactly_its_signal` | — |
| Data-flow taint analysis from untrusted I/O into sinks | 02-06:9,18,39,45; 08-21:39; `security_lens.py:264,820` docstrings | FALSE (docs only) | Removed #3101 (`security_lens.py:1081`); column always 0. The `security_lens.py` docstrings and the `galaxyscope.py` / `detector.py` comments now say it was removed (FIXED #8616, #8694) | Delete from the docs; mark the column a retired placeholder |
| `threat_api_near_db_sink` has about 0% precision | 08-21:43-46 | UNTESTED | Number cited only to #3018/#3019; no artifact | Commit the count or cite as issue-reported |
| Threat density "scaled exponentially by network centrality" | 02-06:18,21,23; README.md:5 | FALSE | Lens never reads centrality; only the opt-in import policy gate applies a linear multiplier (`import_policy_gate.py:317-344`). The `security_lens.py` docstring and `galaxyscope.py` comments now say so (FIXED #8616, #8694); the doc pages still claim it | Scope to the gate, linear, opt-in |
| Entropy threshold "> 7.9" detects packing | 02-06:34 | FALSE | Strings use 4.8 (`security_lens.py:970`); 7.95 is `scan_binary` (`:1019`), reached only from X-Ray | State 4.8 for strings, 7.95 for binaries in X-Ray |
| Entropy finds payloads in "massive string literals"; "thousands of strings in milliseconds" | security/README.md:20,50 | FIXED (#8622) | Literals of 64 to 1,024 characters are checked, on lines of 250+ characters too; the README states that range and no longer says "massive" | A literal over 1,024 characters is still not checked |
| Entropy skips machine-generated files | 02-06:34 | UNTESTED | `security_lens.py:279-283,962`; the auto-gen test does not assert entropy | Add the assertion |
| "C-level" / "C-optimized" entropy | security/README.md:19-20,50 | VAGUE | Pure Python `Counter` (`security_lens.py:708-720`) | "Single-pass Counter-based entropy" |
| Minification guard (>250 chars) avoids ReDoS | 02-06:38,42 | TESTED | `test_security_lens.py::test_minified_fallback_*`, `test_redos_poison.py`; 02-06 "Long lines" now says the lines are emptied and then re-read (#8429) | Blind there: `dead_code`, `homoglyphs` |
| "Hardware-optimized regular expression engines" | 02-06:42 | FALSE | Stdlib `re` only | "Stdlib regex with literal prefilter gates" |
| Detects zero-days and custom obfuscation that bypasses standard signatures | 02-06:9,15; security/README.md:9,50; 02-20:8,14 | VAGUE | No evaluation set exists | "Flags structural shapes worth review" |
| A multiclass ML model predicts Trojans, Stealers, Droppers, Botnets | 02-20; tests/security_auditing/README.md | REMOVED (#8430) | Classifier removed 2026-11-19; no model ever shipped | 02-20 says "Removed: research pending" |
| Shadow patch: hash mutated without version bump, overrides the removed classifier | security/README.md:23,56; 02-20:24,27,45,52; CLI ref:83 | FIXED (#8611, #8629) | `--shadow-patch-detected` is documented as a manual hint; opt-in `--shadow-patch-base REF` compares content and manifest versions (`tests/security_auditing/test_shadow_patch_8431.py`). Its result reaches no report or database output, and an `--incremental` scan does not run it | No further work planned (owner decision) |
| Feature vector integrates Gini, signature counts and "global architectural distances" | 02-20:19 | FALSE (partly) | Distances are frozen constants (`security_auditor.py:453-458`, #1159) | Say so |
| Exact transitive upstream/downstream counts, no 500-file cap | 02-20:18; security/README.md:34,52 | TESTED | `test_security_auditor.py::test_dependency_graph_*` | — |
| "Graph BFS capped at 10,000 nodes" | 02-20:48 | FALSE | No BFS; a 50M work budget (`network_risk_sensor.py:186`) | Describe the work budget |
| ML "introduces non-deterministic confidence scores" | 02-20:40 | VAGUE | `predict_proba` is deterministic; error rate is what is unknown | "Probabilistic scores, unmeasured error rate" |
| Over-permissioned agent binding (orchestrator import + IO + low safety), opt-in | security/README.md:16-18,38,41,54 | TESTED | `test_ai_appsec_sensor.py` | — |
| Dev agent firewall: context exhaustion, hallucination risk, state flux, HITL | security/README.md:39,55-56 | TESTED | `test_dev_agent_firewall.py` (state flux: `test_silent_mutation_risk_detection`) | "Summed risk > 200", not "Technical Debt" |
| Context budget check flags "O(N^3) files" | tests/security_auditing/README.md:31 | FALSE | Only `token_mass > 8000` | "Token mass > 8,000" |
| Pipeline pins flag unpinned installs across YAML, Docker, shell, GitLab | security/README.md:33 | TESTED | `tests/core_engine/test_pipeline_pins.py` | — |
| Manifest parser flags non-standard registries, VCS/file/http refs, ngrok | security/README.md:31 | TESTED | `tests/core_engine/test_manifest_parser.py`; the security README says the parser blocks nothing itself | Done |
| Obscured Payload Exposure metric (biaxial mass, sigmoid 15/2) | 08-19:8-129 | FALSE | `_calc_obscured_payload` no longer exists; removed #1020 | Mark REMOVED like 08-21 |
| Hardcoded Secrets Exposure formula (base, amplifiers, LLM x3, sigmoid 3.0/1.0; paranoid 0.5/2.0) | 08-23:28-89 | TESTED | Matches `signal_processor.py:1964-2008`; `test_signal_processor.py::test_signal_processor_*secrets*` | Document the 100.0 override |
| Amplifiers are prints "near" secrets, dead code "containing" keys | 08-23:23-25 | FALSE | Whole-file counts, no proximity | "File-level counts" |
| Risk bands mean env-var retrieval / test secrets | 08-23:92-94 | VAGUE | No such distinction computed | Plain score bands |
| Secrets score pegged to 100 for critical leaks and synthetic artifacts | (undocumented) | UNTESTED by docs | `signal_processor.py:377-380`, `galaxyscope.py:3784-3800`; code tested | Document it |

## B. README, landing pages, GitHub Action, CLI

| Claim | Where | Tag | Evidence | Fix |
|---|---|---|---|---|
| ML threat classification of Trojans; `[full]` enables it; complements Semgrep | 04-00:37-38,46,57,75; README.md:372-373; zero_dependency_mode.md:10,16,65-74,82 | FALSE | Model not shipped (problem 1) | Say no model ships |
| Action runs ML inference with `full_precision` and a supplied model | github-action-readme.md:71,99 | REMOVED (#8430) | Classifier removed; no model input exists | Drop |
| Gates do not run on `--incremental` scans | github-action-readme.md:71 | FALSE | They do (`galaxyscope.py:4234`; `test_cli_contract.py`) | Delete the sentence |
| `--fail-on-malware` gate | CLI ref:71; zero_dependency_mode.md:71-77,83 | REMOVED (#8430) | Flag removed 2026-11-19 with the classifier | Drop from CLI ref and zero_dependency_mode.md |
| `--fail-on-secrets` fails on "any" unmitigated hardcoded secret | CLI ref:70,176; github-action-readme.md:71 | TESTED | `tests/tools/test_cli_contract.py::test_a_tripped_gate_exits_1_with_every_report_written`; long lines are read since #8429. Still missed: files the scan excludes (probed: `.ini`, `.toml`, and a line over 500 characters in the first 100 lines of a file) | "A detected secret"; link blind spots |
| `--max-risk-exposure` | github-action-readme.md:71; CLI ref | REMOVED (v2.14.0) | It gated on vectors that do not measure risk (#2991); the flag exits 2 and the config key exits 1 | Drop |
| Gates off by default | CLI ref | TESTED | `test_cli_contract.py` | — |
| `--max-systemic-threat` | CLI ref:73 | TESTED (#8605) | `tests/core_engine/test_galaxyscope.py` calls `_enforce_policy_gates` (`test_cicd_policy_enforcement_gates`, `test_max_systemic_threat_gate_at_threshold_and_below`, `test_max_systemic_threat_not_evaluated_without_blast_radius`) | Done |
| `--paranoid` changes only secrets thresholds | CLI ref:81; github-action-readme.md:103-106 | TESTED | `test_signal_processor.py::..._paranoid_mode_skips_clamp`; the log line and `--paranoid` help were reworded (FIXED #8642); `ThreatPolicy` "paranoid" is dead code | Doc pages only |
| `--ai-guardrails` off by default; NULL vs 0 columns | CLI ref:82 | TESTED | `test_record_keeper.py`, `test_galaxyscope.py::test_ai_guardrails_off_by_default` | — |
| AI sensors hunt "RCE Funnels, God-Mode Agents, Context Window Shredders" | wiki/index.md:52 | FALSE | RCE detectors removed | Describe the heuristics plainly |
| Sentinel tools exit 1 and break the build | github-action-readme.md:17,74 | TESTED | `test_vault_sentinel_control.py`, `test_xray_control.py`, `test_import_policy_gate.py::test_strict_mode_enforcement` (the gate CLI part was FALSE, problem 2, fixed in #8595) | — |
| SARIF output | README.md:40,235 | TESTED | `test_sarif_recorder.py`, golden `sarif.json` | — |
| Per-file vectors show where secrets and unsafe calls concentrate | README.md:224 | TESTED | Goldens, planted probes | — |
| Analysis is "identifying potential vulnerabilities", outputs "vulnerability flags" | 04-00:25,51,58 | MEASURED (negative) | validation.md:309-318: per-file risk does not predict defects | Reword as surface description; cite the result |
| Security analysis across "50+ languages" | 04-00:25,45; github-action-readme.md:7 | FALSE | The lens covers 44 (validation.md:193-194) | Derive the number from code |
| Heuristics allow "zero-day detection" | 04-00:63 | VAGUE | No evaluation | Delete |
| "False positive rates are controlled via allowlists" | 04-00:63,68 | VAGUE | Allowlists exist; no FP rate is measured | "Findings can be suppressed" |
| Reachability comparable to Endor Labs / govulncheck | 04-00:42,45,74 | VAGUE | Call graph exists but is not linked to vulnerable symbols | Drop the comparison |
| Relies on NetworkX | 04-00:51 | FALSE | `test_no_networkx_runtime.py` | "Native graph traversal" |
| Scanner runs offline | README.md:345-349; 04-00:41,48,71 | TESTED | `readiness/offline.py`; `test_assess.py` offline probes; tiktoken download caveat | Note `TIKTOKEN_CACHE_DIR` |
| Source "never transmitted to any API … or third-party LLM"; "entire suite" air-gap ready | wiki/index.md:216-217 | FALSE | `port_runner.py` sends source to LLM endpoints (opt-in) | Scope to the scanner; name the exception |
| "Volatile memory buffer", purged after use | wiki/index.md:218 | FALSE | On-disk `mkdtemp`; cache written into the target | Describe actual behaviour |
| "Zero-Trust" labels | wiki page titles and body (`01-01-project-overview.md`), `gitgalaxy/*/README.md` | VAGUE | No defined property; owner ruling A (2026-11-23, #8617) replaces each with the concrete claim. Already replaced: wiki 05-11, 05-12, cookbook SBOM page, mkdocs.yml nav, github-action-readme.md, wiki/index.md, CLAUDE.md, ANTIGRAVITY.md, CONTRIBUTING.md, `gitgalaxy/standards/how_to_add_a_language.md` (prompt now says "the strict rules defined below"); the `galaxyscope.py` / `detector.py` / `dev_agent_firewall.py` labels and the `--ai-guardrails` help no longer say it. Still present in code (owner call, snapshot-pinned): `cobol_refractor_controller.py` report text (`[2] ZERO-TRUST JCL ARCHITECTURE` and two counters), and the `cobol_jcl_forge.py:139` generated-JCL header comment; `cobol_jcl_auditor.py` no longer says it | Replace with the concrete claim (file names stay) |
| Private vulnerability reporting; 48-hour response | SECURITY.md:4-16 | UNTESTED | Reporting is enabled on GitHub; SLA unverifiable | "Aim to respond" |

## C. Supply-chain tools (import policy gate, Vault Sentinel, X-Ray, SBOM, shadow APIs)

| Claim | Where | Tag | Evidence | Fix |
|---|---|---|---|---|
| Standalone gate blocks blacklisted/unknown imports and behavioural threats, exit 1 | enforce-import-policy-gate.md:39-67; supply_chain_security/README.md:79-98,123-139; 04-03:55 | TESTED | Reader fixed in #8595: `_audit_file_to_node` translates the audit JSON; `test_import_policy_gate.py::test_real_audit_json_blacklisted_import_blocks` runs a real scan, then the CLI (exit 1) | Config lists ship empty: say to set them first |
| Gate scans every dependency file inside `node_modules`/`venv` | supply_chain_security/README.md:7,16; enforce…md:10,17 | FIXED (docs) | Code unchanged: both are excluded by config; the supply-chain README and the cookbook now say so | Done |
| Gate flags network requests, typosquatting, I/O hooks, install-time hooks | supply_chain_security/README.md:16,30; tools/README.md:46,72 | FIXED (#8602, docs) | Inside a scan the gate also counts `package.json` install hooks; network requests, typosquatting and I/O hooks are still not gated, and the docs say so | Done |
| Risk categories "Hidden Malware, Data Injection, Secrets Leak" | 04-03:24 | FALSE | One mapped vector, `secrets_risk` | Name it; link the vectors.md caveat |
| Gate hunts homoglyphs, shadow-import steganography, tainted I/O | enforce…md:23-28 | FALSE | Never calls SecurityLens; taint removed | Delete the section |
| 10x multiplier on `package.json` hooks and setup scripts trips on any I/O or execution | supply_chain_security/README.md:40; 04-03:27,49 | FIXED (#8602) | `package.json` is no longer skipped (`test_package_json_is_not_shielded_and_gets_build_multiplier`) and its install hooks are matched by pattern; the multiplier still scales `secrets_risk` only, which the docs now say | Done |
| Audit mode blocks blacklist; strict mode blocks anything not approved | enforce…md:19-20; 04-03:48 | TESTED | `test_zero_trust_import_verification`, `::test_strict_mode_enforcement` (logic) and, on a real scan plus the CLI, `::test_real_audit_json_blacklisted_import_blocks`, `::test_real_audit_json_strict_mode_unapproved_fails_approved_passes` (#8595) | — |
| Alias dereferencing catches dependency confusion | 04-03:20-26; supply_chain_security/README.md:16 | FIXED (#10061) in a scan | A `galaxyscope` scan blocks an `npm:` alias of a blacklisted package (`test_import_policy_gate.py::test_real_scan_resolves_aliases_and_reads_every_manifest`, git and walk census); the gate records it and does not fail the scan. The standalone CLI resolves no aliases. No test shows detection of a dependency-confusion attack beyond the configured lists | Say "`npm:` aliases, scan only", not "catches dependency confusion" |
| Manifest flags hand entries to the gate to block | supply_chain_security/README.md:33,41 | FIXED in part (#8602) | The engine gate counts the flags (`test_manifest_flags_are_threats_with_near_misses`) but does not fail the scan; the standalone CLI does not enforce them | Docs say "counted", not "blocked", in a scan |
| Centrality multiplier | 04-03:28 | TESTED | `test_network_weighting_*`; off by default, and 04-03 and the supply-chain README now say opt-in | Done |
| "RAM-exclusive, zero disk I/O, sub-second across tens of thousands of dependencies" | supply_chain_security/README.md:39; 04-03:52 | VAGUE | CLI spawns a full scan; no benchmark | Drop scale claims |
| Showcase results (Terraform, tRPC, pwntools) | supply_chain_security/README.md:51,58,79-98 | REMOVED | No committed command or output ever existed; the tRPC and pwntools runs were removed from the README in #8604 (the Terraform one was gone earlier) | Re-add only with a committed command and output |
| Sentinel Tier 0 blocks `.pem`, `id_rsa`, `.env` by path | supply_chain_security/README.md:19,32; 04-04:22; deploy-vault-sentinel.md:25 | TESTED | `test_vault_sentinel_control.py::test_a_secret_file_fails_by_its_name_alone`; not zero-I/O | Drop "zero-I/O" |
| Sentinel Tier 1 catches cloud keys, tokens, private keys, passwords | 04-04:9,23; deploy-vault-sentinel.md:6 | TESTED | `test_the_real_detector_fails_ci_on_a_planted_secret` (9 kinds), `test_a_secret_on_a_long_line_fails` | Real-leak eval before effectiveness claims |
| Sentinel catches secrets in commented-out code | supply_chain_security/README.md:19; 04-04:23 | UNTESTED | Raw text is read; no test plants one | Add a case |
| Sentinel uses Shannon entropy | tools/README.md:73; deploy-vault-sentinel.md:14 | FALSE | Reads only `hardcoded_secrets` and `EXTRA_SECRETS`; 04-04:42 itself says no entropy | Remove |
| Sentinel scans `dead_code` too | 04-04:19,41 | FALSE | `restrict_signatures(("hardcoded_secrets",))` | Fix |
| Sentinel outputs the exact secret | deploy-vault-sentinel.md:27,42-43 | FALSE | Code redacts (`vault_sentinel.py:163-165`); no test asserts it | Fix the example; add an assert |
| Allowlist bypasses mock credentials | deploy-vault-sentinel.md:49-53; 04-04:26 | TESTED | `test_sentinel_allowlist_bypass`; default allowlist exempts all `tests/`, undisclosed | Disclose |
| Sentinel "milliseconds" / "thousands of files per second" | supply_chain_security/README.md:18-19; 04-04:15,49 | VAGUE | No artifact | Measure or drop |
| X-Ray flags magic-byte mismatch and embedded executable headers | 04-05:26; supply_chain_security/README.md:22,31 | TESTED | `test_xray_control.py`, `test_disguised_executable_4126.py` | — |
| X-Ray shebang and test-folder exemptions | 04-05:19,27 | TESTED | `test_xray_shebang_shield`, `test_a_real_test_folder_stays_exempt` | — |
| "Entropy > 4.8" flags packed malware | supply_chain_security/README.md:22,31; 04-05:28,49 | FALSE | 4.8 is for string literals; binaries 7.95; dense text runs 5.0; images and archives skip entropy | State each threshold and its scope |
| Reads only the first 8 KB, "O(1) memory", "guarantees" no OOM | supply_chain_security/README.md:42; 04-05:22,48,52,56 | FALSE | Text files up to 5 MB read whole (`_dense_run`); `test_a_large_payload_after_the_first_8_kb_fails` | "8 KB head for binaries; whole text ≤5 MB" |
| Detects steganographic payloads | supply_chain_security/README.md:13; 04-05:9 | FALSE | Images get a header check only | Remove |
| XOR trap: three or more `buf[i] ^= k` | 04-05:29 | TESTED | `test_repeated_indexed_xor_is_flagged_and_named_as_such` | — |
| SBOM `SPOOF_DETECTED` / `UNVERIFIED_MISSING_ON_DISK` | 04-02:22-26 | TESTED | `test_sbom_generator.py` (lens mocked); reads 8 KB per file; any dense 64+ char string marks a package | Rename to "anomaly"; measure FP rate |
| SCA tools "blindly trust" manifests | 04-02:15; supply_chain_security/README.md:5 | VAGUE | No comparison | Reword |
| Blocks compromised packages like xz and colors.js | enforce…md:8,10 | VAGUE | No replay; xz was in build-time test files, not imports | Remove unless replayed |
| Shadow API mapper across 8 frameworks vs Swagger | hunt-shadow-apis.md:14-29 | TESTED | `test_api_network_map.py` | Add known limits |
| tRPC example: three "Ghost APIs" | hunt-shadow-apis.md:50-61 | FALSE | The regex does not read tRPC procedures; these are mapper misses shown as findings | Replace the example |
| "Every Shadow API is a critical security risk" | hunt-shadow-apis.md:8,66 | VAGUE | — | "Each needs review" |

## D. Signals, validation and coverage docs

| Claim | Where | Tag | Evidence | Fix |
|---|---|---|---|---|
| Inference plumbing works; detection quality unproven | zero_dependency_mode.md:81 | TESTED | `test_ml_real_model_2986.py`, `test_ml_boundary_2986.py` | Keep; move it to the short version |
| Rule-based detection unaffected by missing deps | zero_dependency_mode.md:86 | TESTED | zero-dep golden; `test_cli_contract.py` | — |
| `binary_anomaly` / `obfuscation_flag` come from regex signals | zero_dependency_mode.md:84 | TESTED | `record_keeper.py:1859-1897`; `test_record_keeper.py` | — |
| `threat_extension_mismatch` "never set" | signals.md:113,163 (`analysis_lens.py:1902` FIXED #8616) | FALSE (undersells, docs only) | Set by #4126 (`galaxyscope.py:781`); tested | "Zero in the population", not "never set" |
| Tainted-injection, prompt-injection, agentic-RCE columns are placeholders | signals.md:115-117,164-166; signal_coverage_verdicts.md:15; vectors.md:572 | TESTED | `security_lens.py:979-980`; `test_surface_families_contract.py` | Say why (about 0% P/R) |
| Security signals are file-level only | signals.md:12-13,103-162 | TESTED | `test_function_level_scope_8012.py` | — |
| TLS-verification bypass across Go, Python, curl, env, Java, .NET, PowerShell, wget | signal_coverage_verdicts.md:20,44 | TESTED | `test_tls_bypass_*_6239.py` | Add "planted samples only" |
| camelCase secret names still missed | signal_coverage_verdicts.md:39 | FALSE (undersells) | Fixed; `test_embedded_credentials_real_scan_4108.py:32-33` | Remove from the gap list |
| Environment mutation (`__proto__`, LD_PRELOAD, NODE_OPTIONS) | signal_coverage_verdicts.md:25,38 | TESTED | `test_global_env_mutation_probe_4108.py` | — |
| Public API near raw DB call | signal_coverage_verdicts.md:28 | TESTED | `test_api_near_db_sink_real_scan_4108.py` | Note the about 0% precision ancestry |
| Bitwise/crypto needs a 4+ operand XOR chain | signal_coverage_verdicts.md:23 | UNTESTED | No near-miss test | Add one |
| Uniform `risk_secrets_risk` across 44 lens languages | validation.md:192-200 | TESTED | keyword-rosetta planted corpus | — |
| `credential_material` is size-correlated and orthogonal to CVEs | vectors.md:390-413; validation.md:202 | MEASURED | temporal-crucible `exposure_history_report.md`, `ndpi_exposure_report.md`; #2979 | Note nDPI fired on 0 rows |
| `credential_material` will become a count-based flag | vectors.md:402-403; vector_formulas.md:40,169-177 | UNTESTED | Still a density sigmoid; stale line refs | "Planned"; fix refs |
| Structural vectors do not predict defects or CVEs | vectors.md:17-44,114-128; validation.md:293-317,372-386,464 | MEASURED | temporal-crucible HYPOTHESES.md (AUC 0.479 vs LOC 0.531; TOST 0.000) | — |
| `guard_balance` moved after curl security fixes, did not replicate on nDPI | vectors.md:140-162 | MEASURED | HYPOTHESES.md (p 0.0072; nDPI p 0.71) | — |
| Vectors "cleanly"/"reliably" track a security-fix gradient | vectors.md:41-43; validation.md:320-322,468 | FALSE | Gradient collapses at patch grain (problem 8) | "Fix vs non-fix separates; security-specific gradient did not hold" |
| Recidivism and change entropy predict CVE/bug files | vectors.md:31-36,427-437; validation.md:323-334 | MEASURED | HYPOTHESES.md; bh_eval.md (AUC 0.868 vs LOC 0.830) | Both are zero in shipped scans (already stated) |
| Security-fix experiment is "future work" / "planned harness" | validation.md:276-282,400-449 | FALSE | Already run (same page :293, :372) | Rewrite as done |
| Signatures cover secrets, injection surface, dynamic execution, entropy, "other characteristics" | validation.md:350-363 | VAGUE | Injection surface removed | Use the concrete signal list |
| Gate 50.0 cutoff is an uncalibrated sigmoid midpoint | vectors.md:612-622 | TESTED | `test_import_policy_gate.py` | — (honest) |
| FP/FN rates are gated on labelled ground truth | readme_evidence_roadmap.md:36 | TESTED (honest) | No labelled security artifact exists | List the security detectors as gated |
| known_blind_spots.md covers the engine's blind spots | known_blind_spots.md | FIXED | "Blind spot 2" records the long-line state and the whole-file exclusion | Done |

## What exists as evidence today

- **Real-world, labelled, negative:** temporal-crucible's exposure studies (curl and nDPI, about 3,550 snapshots,
  preregistered). Structural exposure does not predict CVEs or defects; `credential_material` fired on 6 of 392 curl
  CVE/control files and 0 of 197 on nDPI. Files: temporal-crucible `docs/HYPOTHESES.md`,
  `docs/exposure_history_report.md`, `docs/ndpi_exposure_report.md`, `docs/bh_eval.md`.
- **Numbers with no committed artifact:** taint about 0% precision and recall (#3101); API-near-SQL about 0% precision
  (#3018); `scan_binary()` flagged 10.5% of ordinary denied files (`galaxyscope.py:773`).
- **Golden-master regression, not effectiveness:** the language-crucible golden flags 7 "Secrets Risk" files, 5 of them
  test fixtures, and reads `CRITICAL_THREATS_DETECTED (Rule-Based)` on a benign corpus.
- **Planted and constructed tests:** the #4108 probe series, `test_tls_bypass_*_6239.py`, `test_hidden_text_*_4108.py`,
  `test_disguised_executable_4126.py`, `test_vault_sentinel_control.py`, `test_xray_control.py`,
  `test_pipeline_pins.py`, `test_manifest_parser.py`, and the synthetic-model `test_ml_real_model_2986.py`.

## Next steps

1. **Fix the FALSE claims**, smallest blast radius first: remove or reword the ML classifier, taint, Obscured Payload,
   shadow-patch, privacy and firewall-scope claims. Split into PRs of at most 5 files each.
2. **Code bugs this audit found** (issues, not doc edits): the gate CLI JSON-key mismatch, the 250-char blind spot,
   the shadow-patch flag, the unread `package.json` hooks and manifest flags, and the tautological
   `--max-systemic-threat` test are fixed as recorded above, and so is alias resolution in a scan (#10061). Open: the
   standalone gate CLI reads no manifests (no alias resolution, no manifest flags), and the `--shadow-patch-base` result
   reaches no output (no further work planned).
3. **Then measure.** A labelled benchmark (known malicious npm and PyPI packages plus reconstructions of recent
   incidents, against benign packages and the population corpus), recall and false alarms per layer, GuardDog as the
   comparison, and a test set locked by date so tuning cannot see it. Until that exists, no security doc should claim
   effectiveness.
