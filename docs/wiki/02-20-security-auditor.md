---
description: "The XGBoost malware classifier was removed on 2026-11-19 (research pending, #8430). What the module does today: exact upstream/downstream reach counts and a manual shadow-patch alert. Git-ref shadow-patch comparison lives in shadow_patch.py."
---
# Security Auditor

> **File Reference:** [`gitgalaxy/security/security_auditor.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/security/security_auditor.py)

## Status: Removed (2026-11-19): research pending
The XGBoost malware classifier and the `--fail-on-malware` flag are removed. No trained model ever shipped, so the classifier never ran in any install and no detection rate was ever measured ([#8430](https://github.com/squid-protocol/gitgalaxy/issues/8430)). A model comes back only with a labelled, measured evaluation: see [#96](https://github.com/squid-protocol/gitgalaxy/issues/96). Until then GitGalaxy makes no malware-classification claim, and the AI threat columns are not produced.

## What the module does today
- **Dependency graph reach (every scan):** counts every file each file transitively depends on (`total_upstream`) and every file that transitively depends on it (`total_downstream`), with their ratios. The counts are exact: one native computation (`graph_engine.reach_counts`: cycle condensation plus reachability bitsets, #3040). It is bounded by a deterministic work budget (`PATH_METRICS_WORK_BUDGET = 50_000_000` edge scans per search, `gitgalaxy/core/network_risk_sensor.py`), which counts work, not time; past it the totals are `None`.
- **Shadow patch (manual hint):** `--shadow-patch-detected` is a manual flag. No hash or version is compared; when it is set, every file with `file_impact > 0.5` gets the alert "SHADOW PATCH (manually asserted via --shadow-patch-detected; no hash or version was compared)". It assigns no class and no score ([#8431](https://github.com/squid-protocol/gitgalaxy/issues/8431)).
- **Shadow patch (git-ref comparison, separate module):** `--shadow-patch-base REF` is handled by [`gitgalaxy/security/shadow_patch.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/security/shadow_patch.py), not by this class. It flags a modified tracked file when the `version` in its nearest `package.json`, `pyproject.toml` (`[project]`) or `Cargo.toml` is the same at `REF` and in the working tree. Added files, manifest edits and files under no readable manifest never flag, and an unreadable `REF` flags nothing without an error. A flag does not mean the change is malicious: a fix that forgot the version bump flags too. Tested in `tests/security_auditing/test_shadow_patch_8431.py`.
  - **Where the result goes:** a full scan stores it in the file's in-memory `telemetry["shadow_patch"]`. No recorder writes that field, so it does not appear in the scan's output files or log. The incremental scan path does not run the comparison.

## Pipeline Integration
- **Inputs:** the repository graph with per-file metrics and resolved dependencies; the `--shadow-patch-detected` flag (`--shadow-patch-base` is read by the pipeline, not by the auditor).
- **Outputs:** upstream/downstream reach counts on every scan.

```mermaid
graph LR
    A[Repository graph] --> B[Security Auditor]
    B --> C[Upstream / downstream reach]
    B --> D[Manual shadow-patch alert]
```

## Limitations
- `--shadow-patch-detected` is a manual hint, not a detection (#8431).
- The `--shadow-patch-base` result is not written to any output yet.
- There is no malware classifier. Structural counts describe code; they do not identify malicious code.

## Future Work
- A classifier returns only with a labelled, date-locked held-out evaluation against a baseline (#96).
- Report the `--shadow-patch-base` result in the scan outputs.

## Related Components
- Network Risk Sensor
- AI AppSec Sensor
- Audit Recorder
