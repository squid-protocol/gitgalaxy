#!/usr/bin/env python3
"""
Dead Key Auditor (#325)

Finds dict keys that a consumer reads (.get("key"), ["key"], .pop("key"))
somewhere in gitgalaxy/, but that no producer anywhere in gitgalaxy/ ever
writes (["key"] = ..., a {"key": ...} literal/comprehension, .setdefault(
"key", ...), or a dict(key=...)/​.update(key=...) keyword). That failure
shape -- a read against a producer that was never built, or was renamed
later without updating the consumer -- was found six independent times by
hand (see #325); this is the "automate the manual diff" half of that issue.

USAGE
    python tests/dead_key_audit.py          # full report, exits 1 if anything
                                             # un-allowlisted is found -- use
                                             # this to re-tune ALLOWLIST or to
                                             # refresh the baseline below.
    python tests/dead_key_audit.py --ci      # baseline-gated regression check
                                             # (see BASELINE below) -- this is
                                             # what CI runs.

BASELINE (#325 sub-task 3)
This repo had 15 confirmed-real, not-yet-fixed instances of this pattern the
day this check was wired into CI (see dead_key_audit_baseline.json). Hard
failing on those immediately would block every unrelated PR until all 15
were fixed first, so `--ci` mode is a REGRESSION gate, not a zero-tolerance
one: it fails only on keys not already in the baseline. Fixing a baselined
key doesn't fail the build either -- shrinking the baseline is a deliberate,
reviewable edit you make yourself (matching #330's "deliberate, reviewable
updates instead of silent overwrite" philosophy for golden_master.json),
not something this script does automatically. `--ci` prints anything it
notices has already been fixed as an FYI, so the baseline doesn't silently
go stale, but it does not fail the build over it.

SCOPE & LIMITATIONS (read before treating a hit as a confirmed bug)
This is a purely syntactic, whole-repo string-literal cross-reference. It
has no type information, so "key" is one flat global namespace regardless
of which dict it actually belongs to -- a real false negative is a key
that's read from an unrelated producer of the same name elsewhere in the
repo, and a real false positive is a key that IS produced, but only via
a runtime-computed key the walker can't resolve to a literal (a variable,
a function return value, etc). The PREFIX_WRITES handling below recovers
the single largest source of that -- f-string-templated keys like
f"sec_{sec_key}" -- but arbitrary indirection (e.g. CORE_MAPPING-style
rule-name remapping through a dict lookup) is still invisible to it.
Treat every hit as a lead to grep-confirm by hand, not a proven bug.

External-schema keys (parsed YAML/JSON config, third-party API responses,
lockfile fields, etc.) are real reads with no producer *in this repo* by
design -- those go in ALLOWLIST below, with a comment saying why.
"""

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAN_ROOTS = [REPO_ROOT / "gitgalaxy"]
BASELINE_PATH = Path(__file__).resolve().parent / "dead_key_audit_baseline.json"

# ==============================================================================
# ALLOWLIST -- tuned from a real run against this repo, not guessed in
# advance (#325's sub-task 2). Each entry is a key this script currently
# flags that is NOT an instance of the #325 pattern. Keep the reason with
# the entry: it's the only thing that lets a future run tell "still valid"
# apart from "the code changed, re-check this."
# ==============================================================================
ALLOWLIST = {
    # The forge's estate dict is built by its caller (tests/tools/equivalence_forged_spring.py forge_estate, #8886), outside
    # gitgalaxy/: the library members of a control-statement dataset, read by BatchForge for a `LIB(MEMBER)` SYSIN.
    "control_members": "BatchForge estate key written by the caller in tests/tools/equivalence_forged_spring.py (#8886)",
    "catalog_seeds": "BatchForge estate key written by the caller in tests/tools/equivalence_forged_spring.py (#8886)",
    # gap-prevalence/1 summary keys written by tests/tools/gap_prevalence.py (outside gitgalaxy/) and read by
    # gitgalaxy/tools/readiness/aggregate.py (#4727).
    "by_era_programs": "gap-prevalence/1 key written by tests/tools/gap_prevalence.py (#4727)",
    "gap": "gap-prevalence/1 key written by tests/tools/gap_prevalence.py (#4727)",
    "shapes": "gap-prevalence/1 key written by tests/tools/gap_prevalence.py (#4727)",
    "whole_now": "gap-prevalence/1 key written by tests/tools/gap_prevalence.py (#4727)",
    # state_rehydrator reads these from a sqlite3.Row of the baseline file_data / excluded_artifacts tables: they are
    # COLUMN names, created by the recorder's CREATE TABLE SQL (record_keeper.py), never a dict literal the walker sees (#8774).
    "raw_state_unreferenced": "file_data column read back from a sqlite3.Row by state_rehydrator (#8774)",
    "exclusion_reason": "excluded_artifacts column read back from a sqlite3.Row by state_rehydrator (#8774)",
    # A scanned repo's own package.json `workspaces` field (core/package_self_reference.py, #4254): never a literal here.
    "workspaces": "scanned repo's package.json key, read by package_self_reference.workspace_packages (#4254)",
    # The equivalence harness (tests/tools/equivalence.py cobc_failure_report) writes it into report.json; port_runner
    # reads it back (#8325). The producer lives outside gitgalaxy/.
    "cobol_compile_failed": "report.json key written by tests/tools/equivalence.py, read by port_runner (#8325)",
    # DFSORT control-statement operands (det/dfsort.py, #4268): the producer is a JCL step's SYSIN text, parsed
    # into an operand dict, never a literal in this repo.
    "FIELDS": "DFSORT SORT / MERGE FIELDS= operand, parsed from a step's SYSIN (#4268)",
    "FORMAT": "DFSORT FORMAT= operand of SORT / MERGE / INCLUDE / OMIT, parsed from a step's SYSIN (#4268)",
    # IMS MFS source-deck keyword operands (det/mfs.py _kv, #4893): parsed from FMT/DFLD and MSG/MFLD statements in
    # an MFS deck, never written by a dict literal in this repo.
    "ATTR": "IMS MFS MFLD ATTR= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "FILL": "IMS MFS MSG / MFLD FILL= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "JUST": "IMS MFS MFLD JUST= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "LTH": "IMS MFS DFLD / MFLD LTH= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "NXT": "IMS MFS MSG NXT= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "POS": "IMS MFS DFLD POS= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    "SOR": "IMS MFS MSG SOR= operand parsed from an MFS deck (det/mfs.py _kv, #4893)",
    # --copy-libraries declaration fields (core/copy_libraries.py, #4265): the producer is the user's
    # JSON / YAML file, never a literal in this repo.
    "libraries": "--copy-libraries declaration: library-name -> directories, read from the user's file (#4265)",
    "syslib": "--copy-libraries declaration: per-program search orders, read from the user's file (#4265)",
    "order": "--copy-libraries declaration: one search order's library-names, read from the user's file (#4265)",
    # package.json fields read from a manifest on disk (core/package_self_reference.py, #3789):
    # the producer is the npm package author, never a literal in this repo.
    "exports": "package.json `exports` field, read from the scanned repo's manifest (#3789)",
    "module": "package.json `module` field, read from the scanned repo's manifest (#3789)",
    # Cargo.toml keys read from a manifest on disk (core/rust_modules.py, #4544): the producer is
    # the crate author, never a literal in this repo.
    "build": "Cargo.toml [package] `build` script path, read from the scanned repo's manifest (#4544)",
    "workspace": "Cargo.toml dependency `workspace = true`, read from the scanned repo's manifest (#4544)",
    # foundry.toml key read from a manifest on disk (core/solidity_imports.py, #10718).
    "remappings": "foundry.toml [profile.default] `remappings`, read from the scanned repo's manifest (#10718)",
    "inheritance_parents": "class_data DB column, copied into the restored class dict by the rehydrator's generic column loop, then folded into `inheritance` (#3786)",
    # cobol_to_java_messaging_forge.py (#5168, X61) keys a TDQUEUE's attributes by the option words `_TD_ATTR.findall`
    # captures from the CSD operand text, so these are written by the CSD deck, never by a literal in this repo.
    "TYPEFILE": "CSD DEFINE TDQUEUE option parsed from the deck's operand text (messaging forge _TD_ATTR, #5168)",
    "INDIRECTNAME": "CSD DEFINE TDQUEUE option parsed from the deck's operand text (messaging forge _TD_ATTR, #5168)",
    "OPENTIME": "CSD DEFINE TDQUEUE option parsed from the deck's operand text (messaging forge _TD_ATTR, #5168)",
    "DSN": "JCL DD keyword parsed from the deck's operand text (core/job_flow.py `_split`); the audit report writes its label from the AUDIT_SECTIONS table (#3383)",
    "COUNTER": "EXEC CICS option keyword parsed from source (det/cics.py parse_exec: GET COUNTER)",
    # --- Parsed source keywords (not a producer/consumer dict contract) ---
    # cics_tasks.py (#3449) keys `opts` by the option words of the EXEC CICS
    # command it just parsed (cics_resources._options), so "CHANNEL" is written
    # by the source text, never by a literal in this repo.
    "CHANNEL": "EXEC CICS option keyword parsed from source (cics_tasks.py, #3449)",
    "LABEL": "EXEC CICS option keyword parsed from source (uow_handlers.py, #3453)",
    "RESP": "EXEC CICS option keyword parsed from source (uow_handlers.py, #3453)",
    "ABCODE": "EXEC CICS option keyword parsed from source (uow_handlers.py, #3453)",
    "KEYS": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "NSYMBOL": "CBL / PROCESS compiler option parsed from source (compiler_options.py; read by mainframe_boundary, #3816)",
    "SORT-RETURN": "COBOL data name looked up in det/gen.py's Gen.items, which is keyed by the program's own parsed "
    "data items: a program may declare an item named SORT-RETURN, shadowing the special register (#4268)",
    # --- Written by an external producer ---
    # archetype_validation.json (#4100) is written by tests/tools/archetype_drift.py,
    # outside gitgalaxy/, and read back by archetype_parity.validation_status.
    "inherits": "archetype_validation.json level key, written by tests/tools/archetype_drift.py (#4100)",
    "brain_fingerprints": "archetype_validation.json key, written by tests/tools/archetype_drift.py (#4100)",
    "engine_version": "archetype_validation.json trained.* key, written by tests/tools/archetype_drift.py (#4100)",
    # Archetype brain keys (#4111): stored in the shipped standards/archetype_brains/*.json, written by the freeze
    # step of the train-archetypes pipeline, not by Python under gitgalaxy/.
    "language_overrides": "repo_archetype_brain.json composition_repo key, read by archetype_classifier (#4111)",
    "min_code_loc_share": "repo_archetype_brain.json language_overrides[] rule key, read by archetype_classifier (#4111)",
    "noncode_archetypes": "file_archetype_brain.json composition_file key, read by archetype_parity (#4111)",
    # The AI agent a Java service ticket goes to returns {"diagnosis", "java_code"}
    # (cobol_to_java_agent_forge's system prompt); the guardrail (#3652) reads it.
    "java_code": "AI agent ticket result, written by the agent (cobol_to_java_guardrail.py, #3652)",
    "raw_arch_api": "file_data column read into EngineFile.signals by zip(SIGNAL_COLUMNS, row) (galaxy_ir.py, #3576)",
    "NAME": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "PATHENTRY": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "PENT": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "RECSZ": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "RELATE": "IDCAMS DEFINE parameter parsed from JCL in-stream data (file_control.py, #3455)",
    "DISP": "JCL operand keyword parsed from source (job_flow.py, #3451)",
    "PGM": "JCL operand keyword parsed from source (job_flow.py, #3451)",
    "PROC": "JCL operand keyword parsed from source (job_flow.py, #3451)",
    "FROM": "EXEC DLI option keyword parsed from source (dli_calls.py, #3450)",
    "INTO": "EXEC DLI option keyword parsed from source (dli_calls.py, #3450)",
    "PCB": "EXEC DLI option keyword parsed from source (dli_calls.py, #3450)",
    "PSB": "EXEC DLI option keyword parsed from source (dli_calls.py, #3450)",
    "ACCESS": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "BYTES": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "DBDNAME": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "DD1": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "PARENT": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "PCBNAME": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "PROCOPT": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    "PSBNAME": "IMS PSBGEN / DBDGEN macro operand parsed from source (ims_gen.py, #3477)",
    # --- COBOL-to-Java det port: keys written dynamically (cobol_to_java/det/) ---
    # cics.parse_exec builds its `opts` dict from the option names it parses out of
    # the EXEC CICS source text, so these are never written as literals.
    "LENGTH": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "RIDFLD": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "MAP": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "MAPSET": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "DATASET": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "FILE": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "ABSTIME": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "COMMAREA": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "CURSOR": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "DATESEP": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "TIMESEP": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "QUEUE": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "QNAME": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "ITEM": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "NUMITEMS": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    "NOT-OVERFLOW": "COBOL phrase name written dynamically from stmt.PHRASES mapping values (det/stmt.py)",
    "RESP2": "EXEC CICS option name parsed from source (det/cics.py parse_exec builds opts keys dynamically)",
    # stmt.PHRASES maps source phrase text to these names; they become dict keys at runtime.
    "NOT-SIZE-ERROR": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    "SIZE-ERROR": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    "AT-END": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    "INVALID-KEY": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    "NOT-AT-END": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    "NOT-INVALID-KEY": "COBOL phrase name written dynamically from the stmt.PHRASES mapping values (det/stmt.py)",
    # --- External package manifests (package.json / composer.json / lockfiles) ---
    # manifest_parser.py and guidestar_lens.py json.load() a THIRD-PARTY file;
    # these keys are that file format's schema, not a dict this repo produces.
    "dependencies": "package.json/composer.json field (manifest_parser.py)",
    "devDependencies": "package.json field (manifest_parser.py)",
    "require": "composer.json field (manifest_parser.py)",
    "require-dev": "composer.json field (manifest_parser.py)",
    "packages": "composer.lock field (manifest_parser.py)",
    "resolved": "composer.lock field (manifest_parser.py)",
    "bin": "package.json field (guidestar_lens.py)",
    "main": "package.json field (guidestar_lens.py)",
    "scripts": "package.json field (guidestar_lens.py)",
    # --- External model/tensor files ---
    # tensor_scanner.py json.loads()'s a .safetensors file's own header; these
    # are that format's reserved/per-tensor keys, not ours.
    "__metadata__": "safetensors header reserved key (tensor_scanner.py)",
    "format": "safetensors per-tensor header field (tensor_scanner.py)",
    "shape": "safetensors per-tensor header field (tensor_scanner.py)",
    # func_ml_brain/repo_model are loaded ML archetype-clustering artifacts;
    # the .get(..., [...]) fallback is explicitly "Bulletproof fallback names
    # if the model dictionary forgets them" per signal_processor.py's own
    # comment -- absence is the designed case, not a bug.
    "cluster_names": "optional ML archetype-model field, has an explicit fallback (signal_processor.py)",
    # file/repo archetype brain keys (archetype_classifier.py): read in Python but
    # WRITTEN in the JSON brains (standards/archetype_brains/*.json) the static walker
    # doesn't parse -- so every key reads as write-less. Not a mismatch.
    "stoich_archetypes": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "stoich_weight": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "aux_features": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "aux_quantiles": "file/repo-archetype-brain key (JSON-written, archetype_classifier.py)",
    "noncode_languages": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "min_coding_loc": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "noncode_bucket": "file-archetype-brain key (JSON-written, archetype_classifier.py)",
    "comp_archetypes": "repo-archetype-brain key (JSON-written, archetype_classifier.py)",
    "comp_weight": "repo-archetype-brain key (JSON-written, archetype_classifier.py)",
    "min_files": "repo-archetype-brain key (JSON-written, archetype_classifier.py)",
    "micro_bucket": "repo-archetype-brain key (JSON-written, archetype_classifier.py)",
    "log_file_count": "repo-archetype-brain aux-quantile key (JSON-written, archetype_classifier.py)",
    "log_total_loc": "repo-archetype-brain aux-quantile key (JSON-written, archetype_classifier.py)",
    "pagerank_gini": "repo-archetype-brain aux-quantile key (JSON-written, archetype_classifier.py)",
    "z_score_params": "archetype-brain key: per-cluster distance stats (JSON-written, archetype_classifier.py)",
    "mean": "archetype-brain z_score_params sub-key (JSON-written, archetype_classifier.py._fit_z)",
    "std": "archetype-brain z_score_params sub-key (JSON-written, archetype_classifier.py._fit_z)",
    # archetype-brain provenance block (#3124/#3125): baked into the JSON brains by
    # gitgalaxy-population-analyses/freeze_archetype_brains.py + backfill_provenance.py
    # (a DIFFERENT repo the walker can't see), read here by archetype_parity.check_brain
    # and llm_recorder's forensic-traceability section. Write-less by construction.
    "provenance": "archetype-brain provenance block (cross-repo JSON-written, archetype_parity.py)",
    "feature_contract_sha": "archetype-brain provenance key (cross-repo JSON-written, archetype_parity.py)",
    "corpus_sha256": "archetype-brain provenance key (cross-repo JSON-written, llm_recorder.py)",
    "engine_commit": "archetype-brain provenance key (cross-repo JSON-written, llm_recorder.py)",
    "trained_at": "archetype-brain provenance key (cross-repo JSON-written, llm_recorder.py)",
    "trainer_commit": "archetype-brain provenance key (cross-repo JSON-written, llm_recorder.py)",
    # --- External YAML/env config ---
    "galaxyscope": "top-level section name in a user's .galaxyscope.yml project config file",
    "GITGALAXY_LICENSE_KEY": "environment variable (os.environ.get), not a repo-produced dict",
    "GITGALAXY_DISABLE_GIT_HISTORY": "environment variable (os.environ.get), not a repo-produced dict (#2976)",
    "GITGALAXY_FILE_COST_OUT": "environment variable (os.environ.get) set by tests/tools/scan_cost_gate.py, not a repo-produced dict (#11022)",
    "GITGALAXY_FILE_FUSE_S": "environment variable (os.environ.get) set by tests/tools/scan_cost_gate.py, not a repo-produced dict (#12359)",
    "GITGALAXY_ASSESS_OFFLINE": "environment variable (os.environ.get) set by the assess subprocess env in tools/readiness/offline.py, not a repo-produced dict (#5235)",
    "GITGALAXY_DET_PROTO": "environment variable (os.environ.get): the det translator's opt-in prototype stages (det/program.proto), set by the person running det_port.py / java_spot.py, not a repo-produced dict (#10822)",
    "GALAXYSCOPE_MAX_WORKERS": "environment variable (os.environ.get), not a repo-produced dict (#2988)",
    "vulnerability_density_min": "optional risk_tuning YAML key (signal_processor.py risk-equation-style tuning)",
    "asymptotic_dampener": "optional risk_tuning YAML key (signal_processor.py)",
    "quarantine": "STATIC_ARCHETYPES app-config constant, read with a graceful string fallback",
    # --- Explicit dual/legacy-schema compatibility shims ---
    # spatial_mapper.py's own docstring: "Safely extracts structural magnitude
    # regardless of which JSON version the pipeline is using."
    "forensics": "legacy-schema compatibility branch (spatial_mapper.py, self-documented)",
    # Defensive SECONDARY key in a.get("primary", a.get("filename", default))
    # fallback chain -- "path"/"name" is the real, always-written key.
    "filename": "defensive fallback alt-key, not the primary key (spatial_mapper.py)",
    # --- SQLite Row column access ---
    # state_rehydrator.py reads sqlite3.Row objects like dicts; these column
    # names live in record_keeper.py's CREATE TABLE schema (confirmed present
    # there), not in a Python dict literal this walker can see.
    "author": "SQLite column, schema confirmed in record_keeper.py (state_rehydrator.py)",
    "file_path": "SQLite column, schema confirmed in record_keeper.py (state_rehydrator.py)",
    "structural_mass": "SQLite column, schema confirmed in record_keeper.py (state_rehydrator.py); #8430 removed the ML feature dict that used to spell it",
    "silo_risk": "SQLite column, schema confirmed in record_keeper.py (state_rehydrator.py); #8430 removed the ML feature dict that used to spell it",
    "src/hacked.py": "test fixture value inside state_rehydrator.py's own embedded test, not a real key",
    # --- Dynamically-keyed dicts (walker can't trace the indirection) ---
    # audit_recorder.py builds a dict keyed by each entry's own "label" value
    # (e.g. {"secrets_risk": {"label": "Secrets Risk Exposure", ...}}), so
    # "Hidden Malware Risk Exposure"/"Secrets Risk Exposure" ARE real keys of
    # the resulting dict -- just not literal at the read site.
    "Hidden Malware Risk Exposure": "dynamically keyed by a config table's 'label' field (audit_recorder.py)",
    "Secrets Risk Exposure": "dynamically keyed by a config table's 'label' field (audit_recorder.py)",
    # signal_processor.py._get_locational_multipliers() writes
    # active_multipliers[signal_key] = multiplier, where signal_key comes from
    # a "Friendly Name" -> short-name `bridge` dict lookup -- confirmed real
    # writes, just one level of variable indirection away from the literal.
    "cog": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "debt": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "async": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "dead": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "obscured": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "secrets": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    "spec": "written via the bridge/signal_key indirection in _get_locational_multipliers (signal_processor.py)",
    # java_target.target_as_dict writes each config section as dict(vars(<its dataclass>)), so the
    # Culture field decimal_point is a real key of the port ticket's target["culture"].
    "decimal_point": "Culture dataclass field, written by target_as_dict's vars() (port tickets, #3984)",
    "key_collation": "Culture dataclass field, written by target_as_dict's vars() (port tickets, #3986)",
    "code_page": "Data dataclass field, written by target_as_dict's vars() (port tickets, #3985)",
    "bidi_layout": "Data dataclass field, written by target_as_dict's vars() (port tickets, #3987)",
    "record_charset": "Data dataclass field, written by target_as_dict's vars() (port tickets, #3987)",
    # --- External user-provided data ---
    "known_programs": "user-provided IR JSON field, documented as external input (log_scanner.py)",
    # --- Regex named-capture-group access, not dict keys ---
    # detector.py's _apply_literal_shield/_slice_by_terminator (#1184) read
    # m.group("comment")/m.groupdict().get("comment") -- a re.Match named
    # group defined inline via (?P<comment>...) in the same function, not a
    # dict this walker can trace a producer for.
    "comment": "regex named-capture-group (?P<comment>...), not a dict key (detector.py, #1184)",
    "heredoc": "regex named-capture-group (?P<heredoc>...) in _apply_literal_shield, not a dict key (detector.py, #2405)",
    "rx": "regex named-capture-group (?P<rx>...) in _apply_literal_shield's ruby regex branch, not a dict key (detector.py, #3646)",
    # --- Delta rehydrate: sqlite Row COLUMN reads (#3220) ---
    # state_rehydrator.load_state reconstructs functions/classes from function_data /
    # class_data via literal sqlite3.Row subscripts (r["func_name"], r["func_archetype"],
    # r["parent_class_id"], r["complexity"], c["_cid"] AS-alias). These are DB columns the
    # recorder wrote, not dicts this repo produces then drops -- the walker can't trace a
    # producer for a Row column, same class as the manifest/model-file keys above.
    "func_name": "function_data column read in state_rehydrator (delta rehydrate, #3220)",
    "func_archetype": "function_data column read in state_rehydrator (delta rehydrate, #3220)",
    "parent_class_id": "function_data column read in state_rehydrator (delta rehydrate, #3220)",
    "complexity": "function_data column read (aliased to func['branch']) in state_rehydrator (#3220)",
    "_cid": "class_data 'cd.id AS _cid' alias read in state_rehydrator (delta rehydrate, #3220)",
    "_fp": "'fd.file_path AS _fp' join alias read in state_rehydrator (delta rehydrate, #3220)",
    "class_name": "class_data column read in state_rehydrator (delta rehydrate, #3220)",
    "_group": "'td.group_name AS _group' alias read in state_rehydrator (transaction rehydrate, #3211-followup)",
    # --- CSD attribute dict, written by a paren-balanced tokenizer (#3211-followup) ---
    # mainframe_boundary._csd_attributes builds attrs[key] = value where `key` is
    # the regex-captured KEYWORD, so PROGRAM/GROUP/PROFILE/TRANSID ARE written --
    # just never as a literal the static walker can trace to a producer.
    "PROGRAM": "CSD attribute, written via _csd_attributes' dynamic setdefault (mainframe_boundary.py, #3211-followup)",
    "GROUP": "CSD attribute, written via _csd_attributes' dynamic setdefault (mainframe_boundary.py, #3211-followup)",
    "PROFILE": "CSD attribute, written via _csd_attributes' dynamic setdefault (mainframe_boundary.py, #3211-followup)",
    "TRANSID": "CSD attribute, written via _csd_attributes' dynamic setdefault (mainframe_boundary.py, #3211-followup)",
    # #3624: job_flow keys an EXEC's operands by the keyword it parsed (`_split`), so PARM is
    # written -- as the JCL text's own keyword, never as a literal the walker can trace.
    "PARM": "JCL EXEC keyword, written via job_flow._split's parsed operands (job_flow.py, #3624)",
    # #3753: the porting loop reads documents other programs write -- an OpenAI-compatible
    # chat response and the equivalence harness's report.json (tests/tools/equivalence.py).
    "choices": "OpenAI-compatible chat completion response field, written by the model server (port_runner.py, #3753)",
    "equal": "equivalence report.json per-output count, written by tests/tools/equivalence.py (port_runner.py, #3753)",
    "feedback": "proof report.json first divergences, written by tests/tools/cics_crucible.py (port_runner.py run --feedback, #3989)",
    # #3356: the same tokenizer's attributes that _csd_resources lifts into
    # csd_resource_data's join columns.
    **{
        k: "CSD attribute, written via _csd_attributes' dynamic setdefault (mainframe_boundary.py, #3356)"
        for k in (
            "DDNAME",
            "DSNAME",
            "DSNAME01",
            "ENTRY",
            "KEYLENGTH",
            "PLAN",
            "RECORDFORMAT",
            "RECORDSIZE",
            "TRANSACTION",
            "TYPE",
        )
    },
    # #5120: cics_macro_tables reads the operand keywords of an assembler macro statement
    # through ims_gen._operands, which keys its dict by the keyword it parsed from the source
    # text (`keyed[k.strip().upper()] = v`) -- a dynamic write, never a literal the walker traces.
    **{
        k: "CICS macro operand keyword, written via ims_gen._operands' dynamic keying (cics_macro_tables.py, #5120)"
        for k in (
            "ABCODE",
            "ACCMETH",
            "DATAID",
            "DESTID",
            "DSCNAME",
            "DTB",
            "ID",
            "INDDEST",
            "INDEST",
            "JFILEID",
            "KEYLEN",
            "LRECL",
            "PGMLANG",
            "PGMSTAT",
            "PLANI",
            "PLNEXIT",
            "PLNPGME",
            "PLNPGMI",
            "RDONAME",
            "RECFORM",
            "RECOVER",
            "RECSIZE",
            "RES",
            "RMTNAME",
            "SIGNID",
            "SUBID",
            "SUFFIX",
            "SYSIDNT",
            "THRDA",
            "THRDMAX",
            "THRDS",
            "TRIGLEV",
            "TRMIDNT",
            "TRNPRTY",
            "TWAIT",
            "TXID",
            "USAGE",
        )
    },
    # --- Generated code-page tables (#3816 part 3a) ---
    # ebcdic_dbcs.py reads gitgalaxy/core/ebcdic_dbcs/*.json, which tests/tools/gen_ebcdic_dbcs.py
    # writes from the JDK -- the writer lives outside gitgalaxy/, where the walker does not look.
    "sbcs": "EBCDIC DBCS table key (JSON-written by tests/tools/gen_ebcdic_dbcs.py)",
    "dbcs": "EBCDIC DBCS table key (JSON-written by tests/tools/gen_ebcdic_dbcs.py)",
    "encode_overrides": "EBCDIC DBCS table key (JSON-written by tests/tools/gen_ebcdic_dbcs.py)",
    # Assembler DCB operand: written by the `{key: keys[key] for key in _ASM_DCB_KEYS}` comprehension (#11688).
    "macrf": "DCB keyword copied from the source by det/contract.py _asm_dcbs, a comprehension the walker cannot see",
}


class KeyUsage(NamedTuple):
    file: str
    line: int


def _string_const(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _fstring_prefix(node: ast.expr | None) -> str | None:
    """
    For an f-string key like f"sec_{sec_key}", returns the leading literal
    text ("sec_") a write to that templated key would always start with.
    Returns None for anything that isn't a JoinedStr with a leading literal
    ast.Constant segment (e.g. f"{x}_suffix" has no usable prefix).
    """
    if not isinstance(node, ast.JoinedStr) or not node.values:
        return None
    first = node.values[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value:
        return first.value
    return None


class KeyVisitor(ast.NodeVisitor):
    """
    Walks one module's AST, recording every string-literal dict key read or
    written in it. Deliberately conservative: only exact string constants
    (plus the f-string PREFIX_WRITES special case below) are recorded --
    anything keyed by a variable or function call is invisible to this pass
    rather than guessed at.
    """

    def __init__(self, filename: str):
        self.filename = filename
        self.reads: dict[str, list[KeyUsage]] = {}
        self.writes: set[str] = set()
        self.prefix_writes: set[str] = set()

    def _record_read(self, key: str, node: ast.AST) -> None:
        self.reads.setdefault(key, []).append(KeyUsage(self.filename, node.lineno))

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = _string_const(node.slice)
        if key is not None:
            if isinstance(node.ctx, ast.Load):
                self._record_read(key, node)
            elif isinstance(node.ctx, ast.Store):
                self.writes.add(key)
        elif isinstance(node.ctx, ast.Store):
            prefix = _fstring_prefix(node.slice)
            if prefix:
                self.prefix_writes.add(prefix)
        self.generic_visit(node)

    def visit_Dict(self, node: ast.Dict) -> None:
        for k in node.keys:
            key = _string_const(k)
            if key is not None:
                self.writes.add(key)
        self.generic_visit(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:
        prefix = _fstring_prefix(node.key)
        if prefix:
            self.prefix_writes.add(prefix)
        key = _string_const(node.key)
        if key is not None:
            self.writes.add(key)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute):
            if func.attr in ("get", "pop") and node.args:
                key = _string_const(node.args[0])
                if key is not None:
                    self._record_read(key, node)
            elif func.attr == "setdefault" and node.args:
                key = _string_const(node.args[0])
                if key is not None:
                    self.writes.add(key)
                else:
                    prefix = _fstring_prefix(node.args[0])
                    if prefix:
                        self.prefix_writes.add(prefix)
            elif func.attr == "update":
                for kw in node.keywords:
                    if kw.arg:
                        self.writes.add(kw.arg)
        elif isinstance(func, ast.Name) and func.id == "dict":
            for kw in node.keywords:
                if kw.arg:
                    self.writes.add(kw.arg)
        self.generic_visit(node)


def iter_python_files(roots: list[Path]):
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            yield path


def scan() -> tuple:
    all_reads: dict[str, list[KeyUsage]] = {}
    all_writes: set[str] = set()
    all_prefix_writes: set[str] = set()

    for path in iter_python_files(SCAN_ROOTS):
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (SyntaxError, UnicodeDecodeError):
            continue

        try:
            rel = str(path.relative_to(REPO_ROOT))
        except ValueError:
            # Only reachable when SCAN_ROOTS points outside REPO_ROOT, e.g.
            # this module's own tests pointing it at a tmp_path fixture.
            rel = str(path)
        visitor = KeyVisitor(rel)
        visitor.visit(tree)

        for key, usages in visitor.reads.items():
            all_reads.setdefault(key, []).extend(usages)
        all_writes.update(visitor.writes)
        all_prefix_writes.update(visitor.prefix_writes)

    return all_reads, all_writes, all_prefix_writes


def find_dead_keys() -> dict[str, list[KeyUsage]]:
    reads, writes, prefix_writes = scan()
    dead = {}
    for key, usages in reads.items():
        if key in writes:
            continue
        if any(key.startswith(prefix) for prefix in prefix_writes):
            continue
        if key in ALLOWLIST:
            continue
        dead[key] = usages
    return dead


def load_baseline() -> dict[str, str]:
    """Returns {key: reason} for every already-known, not-yet-fixed lead."""
    if not BASELINE_PATH.exists():
        return {}
    with open(BASELINE_PATH, encoding="utf-8") as f:
        return json.load(f)


def _print_dead_keys(dead: dict[str, list[KeyUsage]]) -> None:
    for key in sorted(dead, key=lambda k: (-len(dead[k]), k)):
        usages = dead[key]
        print(f'  "{key}"  ({len(usages)} read site(s))')
        for usage in usages[:5]:
            print(f"      {usage.file}:{usage.line}")
        if len(usages) > 5:
            print(f"      ... and {len(usages) - 5} more")
        print()


def run_full_report() -> int:
    dead = find_dead_keys()
    if not dead:
        print("Dead Key Auditor: no un-allowlisted read-without-write keys found.")
        return 0

    print(f"Dead Key Auditor: {len(dead)} key(s) read but never written anywhere in gitgalaxy/:\n")
    _print_dead_keys(dead)
    print(
        "Each hit above is a LEAD, not a confirmed bug -- see the module docstring's "
        '"SCOPE & LIMITATIONS" section before filing an issue.'
    )
    return 1


def run_ci_check() -> int:
    """
    Baseline-gated regression check (#325 sub-task 3): fails only on keys
    NOT already in dead_key_audit_baseline.json. See the module docstring's
    BASELINE section for why this isn't a zero-tolerance check.
    """
    dead = find_dead_keys()
    baseline = load_baseline()

    new_keys = {key: usages for key, usages in dead.items() if key not in baseline}
    resolved_keys = sorted(set(baseline) - set(dead))

    if resolved_keys:
        print("Dead Key Auditor: FYI -- these baselined keys are no longer flagged (fixed, or now allowlisted).")
        print("Consider removing them from dead_key_audit_baseline.json in this PR:\n")
        for key in resolved_keys:
            print(f'  "{key}"  -- {baseline[key]}')
        print()

    if not new_keys:
        print(f"Dead Key Auditor: no NEW read-without-write keys beyond the {len(baseline)}-key baseline.")
        return 0

    print(f"Dead Key Auditor: {len(new_keys)} NEW key(s) read but never written anywhere in gitgalaxy/:\n")
    _print_dead_keys(new_keys)
    print(
        "Each hit above is a LEAD, not a confirmed bug -- see the module docstring's "
        '"SCOPE & LIMITATIONS" section. From here:\n'
        "  - Confirmed false positive (walker limitation)? Add it to ALLOWLIST with a reason.\n"
        "  - Confirmed real instance of #325's pattern, not fixing it in this PR? Add it to\n"
        "    dead_key_audit_baseline.json with a reason, and consider filing an issue.\n"
        "  - Otherwise, fix the actual read/write mismatch."
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--ci",
        action="store_true",
        help="Baseline-gated regression check (what CI runs) instead of the full report.",
    )
    args = parser.parse_args()
    return run_ci_check() if args.ci else run_full_report()


if __name__ == "__main__":
    sys.exit(main())
