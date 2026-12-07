# Security & Auditing Test Suite

[GitGalaxy](../../README.md) / [tests](../README.md) / **security_auditing**

This directory contains the validation suite for GitGalaxy's security, auditing, and threat
intelligence sensors.

The sensors read source text and file bytes; they never execute the target code. These tests
check each sensor's logic against planted or synthetic input, and, where a sensor used to claim
more than a static, dataflow-free engine can do, that the claim stays removed (see the
`test_ai_appsec_sensor.py` entry below). Most tests prove logic, not detection quality on real
code: no recall has been measured.

---

### Running This Suite

These tests exercise the threat sensors against embedded malware signatures, corrupted JSON
schemas, and pathological input. To run this suite in isolation:

```bash
python -m pytest tests/security_auditing/ -v
```

---

### Test Index

#### 1. AI Governance & Agent Guardrails
Validates the sensors that monitor LLMs and autonomous agents interacting with the codebase.
* **`test_dev_agent_firewall.py`** — Validates the [Dev Agent Firewall](../../docs/wiki/02-18-dev-agent-firewall.md). Proves the engine flags files whose size/complexity would blow an agent's context budget (`token_mass` above 8,000), flags mutations to files with low test coverage, and enforces human-in-the-loop gates based on calculated blast radius.
* **`test_ai_appsec_sensor.py`** — Validates the [AI AppSec Sensor](../../docs/wiki/02-17-ai-appsec-sensor.md). As of [#1102](https://github.com/squid-protocol/gitgalaxy/issues/1102), this only proves one signal: an over-permissioned agent binding — an LLM orchestration framework (LangChain, LlamaIndex) imported alongside raw network/disk I/O and below-threshold defensive-programming density. A regex-only engine with no dataflow tracing can't prove code execution or exfiltration actually occurs, so the sensor no longer claims to detect it; `test_report_no_longer_contains_removed_cooccurrence_keys` is a regression test guarding against that claim quietly coming back.
* **`test_tensor_auditor.py`** — Validates the [Neural Auditor](../../docs/wiki/02-19-neural-auditor.md). Proves the local scanner can parse `.safetensors` and `.gguf` binary headers to extract quantization and parameter counts without loading the full model into memory.

#### 2. Supply Chain & Vault Security
Validates the perimeter defenses that block hostile dependencies and credential leaks.
* **`test_import_policy_gate.py`** — Validates the [Import Policy Gate](../../docs/wiki/04-03-import-policy-gate.md). Proves the import slicer enforces strict-mode allowlists, cross-references physical imports against known-bad packages, and correctly skips minified data files rather than misparsing them.
* **`test_vault_sentinel.py`** — Validates the [Vault Sentinel](../../docs/wiki/04-04-vault-sentinel.md). Proves the two-layer secrets scanner blocks forbidden file extensions outright and separately halts the pipeline on a deep-scan match for hardcoded `AKIA`-prefixed AWS keys in otherwise ordinary source code.
* **`test_binary_anomaly_detector.py`** — Validates the [Binary Anomaly Detector](../../docs/wiki/04-05-binary-anomaly-detector.md). Proves the binary inspector catches magic-byte mismatches (e.g. an executable disguised as a `.jpg`), flags high-entropy payloads consistent with encryption, and enforces the shebang check.
* **`test_sbom_generator.py`** (in [`tests/tools_recorders/`](../tools_recorders)) — Validates the [SBOM Generator](../../docs/wiki/04-02-sbom-generator.md). Proves the manifest slicer translates threat state into compliant CycloneDX JSON without blindly trusting package names.

#### 3. Graph Analysis & Ecosystem Compliance
Validates the dependency-graph math and destructive-cleanup pipelines.
* **`test_security_auditor.py`** — Validates the [Security Auditor](../../docs/wiki/02-20-security-auditor.md). The XGBoost classifier was removed (#8430), so this proves only the dependency-graph resolution (GitGalaxy's own exact graph engine, #3040; no NetworkX at runtime, compared against NetworkX where it is installed), the manual `--shadow-patch-detected` alert (#8431), and that the classifier and its switches are gone.
* **`test_shadow_patch_8431.py`** — the git-ref comparison behind `--shadow-patch-base` (`gitgalaxy/security/shadow_patch.py`), on small temporary git repositories: a changed file with an unchanged manifest version flags; a version bump, an unchanged file, a manifest edit and an unreadable ref do not. It tests the module, not whether a scan's output files show the result.
* **`test_network_risk_sensor.py`** — Validates the [Network Risk Sensor](../../docs/wiki/02-16-network-risk-sensor.md). Proves the engine computes PageRank (blast radius) and betweenness centrality correctly across the dependency graph.

#### 4. Other suites in this directory
* **`test_security_lens.py`** — the [Security Lens](../../docs/wiki/02-06-security-lens.md): SAST signatures and obfuscation-entropy detection.
* **`test_statistical_auditor.py`** — `gitgalaxy/metrics/statistical_auditor.py`, the consensus engine and its zero-density threshold.
* **`test_api_network_map.py`**, **`test_pii_leak_hunter.py`**, **`test_terabyte_log_scanner.py`** — the [Full API Network Map](../../docs/wiki/04-01-full-api-network-map.md), [PII Leak Hunter](../../docs/wiki/04-06-pii-leak-hunter.md) and [Terabyte Log Scanner](../../docs/wiki/04-07-terabyte-log-scanner.md) tools.
* **`test_vault_sentinel_control.py`**, **`test_xray_control.py`** (#7155) — the real Vault Sentinel and X-Ray detectors over planted inert content, nothing mocked (the `test_vault_sentinel.py` / `test_binary_anomaly_detector.py` suites above mock the lens, so they prove the exit code, not detection).
* **`test_dependency_audit_cache.py`**, **`test_redos_poison.py`**, and the issue-numbered regressions (`test_<topic>_<issue>.py`: import resolution, TLS bypass, SAST noise, secrets shunt, threat inflation, signal probes).
