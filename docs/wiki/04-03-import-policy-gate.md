---
description: "> **File Reference:** [gitgalaxy/tools/supply_chain_security/import_policy_gate.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/t..."
---
# Import Policy Gate (Import and Secrets-Risk Gate)

> **File Reference:** [gitgalaxy/tools/supply_chain_security/import_policy_gate.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/supply_chain_security/import_policy_gate.py)

> **Fixed in #8595 (#8428):** the standalone `import-policy-gate` CLI, and `tool: import-policy-gate` in the GitHub Action, now read the audit JSON's real keys and exit 1 on a counted threat; before the fix they never blocked. The engine-internal call in `galaxyscope.py` (`run_import_gate_audit(repository_graph, ...)`) records its result in the scan summary (`ecosystem_audits.import_policy_gate`) and does not fail the scan. Further enforcement changes were made in #8432.

## Engineering Summary
The Import Policy Gate is a gate over the scanned repository's own files. It compares each file's imports with configured block and allow lists, and checks one behavioural risk score the engine has already computed. It does not read installed dependency code: `node_modules`, `venv`, `.venv`, `vendor` and `third_party` are excluded by the default scan config (`gitgalaxy/standards/gitgalaxy_config.py`).

## Purpose
Fail a build when the repository imports a blocked package (audit mode) or an unapproved one (strict mode), or when a file's secrets-risk score crosses the threshold. Inside a scan it also counts flagged manifest entries, but a scan is not failed by the gate.

## Design
### Input
Inside a scan the gate reads the engine's in-memory file graph (`parsed_files`): per file, `raw_imports`, `risk_vector` and, when centrality weighting is on, `telemetry.network_metrics`. The standalone CLI reads a GalaxyScope audit JSON instead and translates each file entry into that shape (`_audit_file_to_node`): imports from `9. Extracted Dependencies`, risk scores from `4. Vulnerability & Risk Exposures` (a `%` string per risk label, or `[UNSCANNED - NO DATA]`, read as 0). The CLI has no `telemetry.network_metrics`, so `IMPORT_GATE_NETWORK_WEIGHTING` has no effect there. Lists and flags come from the resolved config (`.galaxyscope.yaml` over `gitgalaxy_config.py`).

### Import Verification & Alias Resolution
Imports are normalized to a root package name (relative imports dropped, deep module paths collapsed). Then:

* **Audit mode (default):** a package in `BLACKLISTED_IMPORTS` is blocked; everything else passes. `BLACKLISTED_IMPORTS` ships empty, so audit mode blocks nothing until you add entries.
* **Strict mode (`STRICT_IMPORT_MODE = True`):** anything not in `APPROVED_IMPORTS` is also blocked.

The function can resolve an aliased package to its true name before the blacklist check (`test_alias_spoofing_detection`, on a hand-built alias map). A `galaxyscope` scan follows an `npm:` alias from the nearest manifest directory that renames the name: the import is blocked if either the written name or the package behind it is blacklisted, and approved only if the package behind it is approved. The standalone CLI passes an empty alias map, so it does not resolve aliases.

### Manifest Flags (scan only)
Inside a scan, each of these counts as a threat in both modes (`manifest_flag_findings`):

* **Install hook:** a `preinstall`, `install`, `postinstall` or `prepare` script in `package.json` that matches a fetch-or-eval pattern (`curl`, `wget`, `Invoke-WebRequest`, a pipe into a shell or interpreter, `eval`, `base64` decoding). Other scripts are not flagged.
* **Direct reference:** a parsed dependency value that starts with `file:`, `github:`, `git+`, `http:`, `hg+`, `svn+` or `bzr+`. An `https:` tarball URL is not flagged.
* **Insecure registry:** an `http://` repository in `build.gradle` / `build.gradle.kts`, or a direct reference to an ngrok or localtunnel host.

A scan reads `package.json`, `package-lock.json`, `requirements.txt`, `pip.conf`, `pip.ini`, `.pypirc`, `pyproject.toml`, `yarn.lock`, `build.gradle` and `build.gradle.kts` outside ignored directories, including files it does not parse as source. Symlinked manifests are skipped, and nothing is reported when the scan parses no file at all. The standalone CLI reads no manifests, so none of these flags apply there.

### Behavioural Gate
The gate reads one risk vector from `SignalProcessor.RISK_SCHEMA`: `secrets_risk`, labelled "Secrets Leak Risk" (`_IMPORT_GATE_RISK_MAP` in `import_policy_gate.py`). A file is flagged when the score, after multipliers, reaches 50 (`_IMPORT_GATE_BLOCK_THRESHOLD`). No other risk category is gated. This vector is REWORK-flagged as a formula artifact (#2979); see [`docs/vectors.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md).

### Multipliers
1. **Build-time multiplier (10x):** the secrets-risk score is multiplied by 10 for files named setup.py, `build.rs`, `preinstall.js`, `postinstall.js` or `package.json` (`test_build_time_execution_multiplier`, `test_package_json_is_not_shielded_and_gets_build_multiplier`). This multiplies the secrets score only; install-hook commands are checked separately, as a manifest flag.
2. **Network-centrality multiplier (opt-in):** off unless `IMPORT_GATE_NETWORK_WEIGHTING = True`. When on, files with a normalized blast radius above 1.0 or betweenness above 0.05 get a higher multiplier (`test_network_weighting_*`).

### Skipped files
* Extensions treated as inert: `.svg`, `.xml`, `.jelly`, `.html`, `.css`, `.md`, `.json` (except `package.json`), `.yaml`, `.yml`, `.txt`, `.properties`, and `.d.ts`. The skip applies to the behavioural gate; imports are still checked.
* Files under a directory named exactly `test` or `tests` (any letter case) skip the behavioural gate. File names are not matched (`test_test_path_skip_is_anchored`).
* Paths in `ALLOWLIST_PATHS` are evaluated, but a strict-mode unknown or a secrets-risk file there is counted as an allowlist bypass rather than a threat. A blacklisted import is always a threat.

## Pipeline Integration
```mermaid
graph LR
    A[In-memory file graph] --> B[Import normalizer and alias resolver]
    C[Resolved config] --> B
    B --> D[Blacklist / strict-mode check]
    A --> E[secrets_risk x multipliers >= 50?]
    D --> F[Gate result]
    G[Manifest flags: scan only] --> F
    E --> F
```

In a `galaxyscope` scan the result is attached to the scan summary. The standalone CLI exits 1 when it counts threats (blacklisted imports, strict-mode unknowns, secrets-risk files). A scan's result also counts manifest flags.

## Evidence
The import checks, alias resolution and multipliers are tested with hand-built file entries (`tests/security_auditing/test_import_policy_gate.py`). Since #8595 the CLI is also tested end to end: a real scan of a planted repo, then the CLI on the resulting audit JSON (`test_real_audit_json_*`, `test_audit_risk_exposure_round_trips_to_the_firewall`). Before that, no test did, which is how #8428 went unnoticed. Manifest flags are tested on a parsed manifest and a hand-built file list (`test_manifest_flags_are_threats_with_near_misses`). Alias resolution and the collection of each manifest name are also tested in a real scan of a planted repo (`test_real_scan_resolves_aliases_and_reads_every_manifest`). There is no measured detection rate on real compromised packages.

## Tradeoffs
* **Strict mode vs. developer velocity:** strict mode fails on every new dependency until it is approved.
* **Build-time multiplier vs. false positives:** a build script with a modest secrets-risk score can be blocked; exempt it with `ALLOWLIST_PATHS`.

## Limitations
* Only static imports are read. Dynamic imports (strings built at runtime) are not.
* `secrets_risk` is the only behavioural score gated. Network calls, process execution and typosquatting are not checked. Install hooks are checked only inside a scan, by pattern, in `package.json`.
* Only `npm:` aliases are followed, and only inside a scan; the standalone CLI resolves none (above).
* Installed dependencies are excluded by the default config.
* Accuracy depends on the engine's import extraction for each language.

## Related Components
* [GitGalaxy Platform](https://gitgalaxy.io/)
* [⬅️ Back to Master Index](index.md)

