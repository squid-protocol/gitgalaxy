# Supply chain and CI/CD checks

[GitGalaxy](../../../README.md) / [gitgalaxy](../../README.md) / [tools](../README.md) / **supply_chain_security**

This folder holds three command-line checks: an import policy gate, a secrets scanner (Vault Sentinel), and a file anomaly detector (X-Ray).

Software Composition Analysis (SCA) tools typically work from manifests: they read `package.json` or `requirements.txt` and look the declared versions up in CVE databases. The tools here instead read the repository's own source and files with GitGalaxy's structural signature engine. They do not replace an SCA tool, and no comparison against one has been run.

> **Fixed in #8595 (#8428):** the standalone `gitgalaxy check imports` CLI, and `tool: import-policy-gate` in the GitHub Action, now read the audit JSON's real keys (`9. Extracted Dependencies`, `4. Vulnerability & Risk Exposures`). Before the fix they read keys the audit JSON lacks, skipped every check and always exited 0. The CLI now exits 1 on a blacklisted import and, in strict mode, on an unapproved one (`test_real_audit_json_blacklisted_import_blocks`, `test_real_audit_json_strict_mode_unapproved_fails_approved_passes`: a real scan of a planted repo, then the CLI on the audit JSON). The engine-internal call (`galaxyscope.py`, `run_import_gate_audit(repository_graph, ...)`) records its result in the scan summary (`ecosystem_audits.import_policy_gate`) and does not fail the scan. The fix and the `gitgalaxy check imports` name ship in v2.13.0; v2.12.0 and earlier name the tool `supply-chain-firewall`. Known remaining gaps are stated under each check below.

---

## What each tool checks

### 1. Import Policy Gate (`import_policy_gate.py`)
The gate gates the repository's **own** files. `node_modules`, `venv`, `.venv`, `vendor` and `third_party` are excluded by the default scan config (`gitgalaxy/standards/gitgalaxy_config.py`), so installed dependency code is not read. For each scanned file it checks two things:

* **Imports.** Each import in the file is reduced to its root package and compared with the config lists. Audit mode (default) blocks packages in `BLACKLISTED_IMPORTS`; strict mode (`STRICT_IMPORT_MODE = True`) also blocks anything not in `APPROVED_IMPORTS`. `BLACKLISTED_IMPORTS` ships empty, so audit mode blocks nothing until you add entries. In a `gitgalaxy scan` run the gate also follows an `npm:` alias from the nearest manifest directory that renames the name: it is blocked if either the imported name or the package behind it is blacklisted, and approved only if the package behind it is approved. The standalone CLI reads no manifests, so it does not resolve aliases.
* **One behavioral score.** The gate reads a single risk vector, `secrets_risk`, from the scores the engine already computed (`_IMPORT_GATE_RISK_MAP`), and flags the file when the score reaches 50. The score is multiplied by 10 for files named setup.py, `build.rs`, `preinstall.js`, `postinstall.js` or `package.json`. A network-centrality multiplier exists but is off unless `IMPORT_GATE_NETWORK_WEIGHTING = True`.

What it does **not** do: it does not detect network requests, typosquatting or I/O hooks. `package.json` is no longer skipped by the inert-file shield, so it gets the 10x build-time multiplier (on `secrets_risk` only). Files under a directory named `test` or `tests` are still skipped (an anchored path-component match; the filename no longer counts, so `src/helper_test.py` is gated, #8432); a payload placed in a `tests/` directory is not gated. The engine's typosquat check only logs and counts.

### 2. Vault Sentinel (`vault_sentinel.py`)
Two tiers. Tier 0 fails a file by its name alone (for example `.pem`, `id_rsa`, `.env`). Tier 1 reads file content and reports `hardcoded_secrets` matches (cloud keys, tokens, private keys, passwords) plus the extra patterns in `gitgalaxy/security/secret_text.py`'s `EXTRA_SECRETS`, and a written-out password in a dependency address (`https://user:password@host`) in a manifest (#12621). It runs no entropy check: the scan reads only the `hardcoded_secrets` count. It also counts mainframe credential shapes (JCL `PASSWORD=` and `PARM=`, in-stream FTP `USER`/`PASS`, Db2 `CONNECT ... USING` with a literal, REXX/CLIST literals next to a user ID) from `gitgalaxy/security/mainframe_secrets.py` (#8625); symbolics, host variables, comments and documentation members stay quiet (`test_vault_sentinel_mainframe.py`). Both tiers are tested on planted inputs (`test_vault_sentinel_control.py`); there is no measured recall on real leaks.

### 3. X-Ray / Binary Anomaly Detector (`binary_anomaly_detector.py`)
Checks files for byte-level anomalies:

* **Magic-byte mismatch:** a file whose first bytes do not match its extension (for example an executable named `logo.png`).
* **Embedded execution headers** in the first 8 KB: ELF, Mach-O, WebAssembly and a shell shebang (`#!` immediately followed by `/bin/`) anywhere; `MZ` only at offset 0. Such a shebang in a `.sh`/`.bash`/`.zsh`/`.command` file is exempt. Because the check reads raw bytes, a text file that merely quotes that shebang (this README once did) is flagged too.
* **Entropy, three thresholds with different scopes:** string literals in the first 8 KB, Shannon entropy above 4.8; the first 8 KB read as raw bytes (`scan_binary`), above 7.95; long encoded runs (256+ characters) anywhere in a text file, above 5.0 (`DENSE_RUN_ENTROPY`). Files with an extension in `XRAY_BYPASS_EXTENSIONS` (by default `.json`, `.gz`, `.zip`, `.tar`, `.png`, `.jpg`, `.jpeg`, `.ico`, `.yml`) get the magic-byte check only.
* **Repeated indexed XOR:** three or more `buf[i] ^= k;` statements.

These checks are tested on planted inputs (`test_xray_control.py`, `test_disguised_executable_4126.py`); there is no measured detection rate on real malware. Images are checked only for a matching header; steganography is not detected.

### 4. Manifest Auditor (`manifest_parser.py`, in `gitgalaxy/security/`)
Parses NPM and PyPI manifests into a resolution map, normalizes aliases to their upstream package names, and flags direct-URI resolutions and insecure registry settings (for example `ngrok` hosts in `pip.conf`). A scan passes it every `package.json`, `package-lock.json`, `requirements.txt`, `pip.conf`, `pip.ini`, `.pypirc`, `pyproject.toml`, `yarn.lock`, `build.gradle` and `build.gradle.kts` outside ignored directories, including files the scan does not parse as source (symlinks are skipped, and nothing is reported when the scan parses no file at all). The alias map and flags are passed to the engine-internal gate. The gate counts the flags as threats: `INSECURE_REGISTRY_*` (http registries, ngrok, localtunnel), direct file / git / http references, and `INSTALL_HOOK_*` (a `preinstall` / `install` / `postinstall` / `prepare` script that runs curl, wget, eval, or pipes to a shell). A benign hook such as `node-gyp rebuild` is not flagged. The standalone `import_policy_gate.py <results.json>` CLI still passes an empty alias map, so it does not enforce them (separate issue in #8427); The manifest parser records `https://` tarball references, but the gate does not count them (its direct-reference prefixes include `http:`, not `https:`).

---

## Memory and file size (X-Ray)

X-Ray reads the first 8 KB of every file for the header, XOR and string-entropy checks. The dense-run check then reads the **whole** file when it is text (no NUL byte in the first 8 KB) and no larger than 5 MB (`MAX_DENSE_SCAN_BYTES`); this is how a payload past the first 8 KB is caught (`test_a_large_payload_after_the_first_8_kb_fails`). Binary files and text files over 5 MB are only read up to 8 KB, so anything past that point in them is not examined.

---

## Showcase runs removed

Earlier versions of this page showed single-run results for the gate on Terraform, Vault Sentinel on tRPC and X-Ray on pwntools (timings and finding counts, with demo GIFs). No command, config or output artifact was committed for any of them, and the gate one could not have been produced by the CLI of the time (#8428). They were removed because the numbers could not be verified (#8426, section C). The planted-input tests named above pin the behavior of each tool.

---

## CI/CD & Pre-Commit Integration

Vault Sentinel and X-Ray exit 1 on a finding, so they can fail a commit hook or a CI step. The gate CLI does too (exit 1 on a counted threat).

**Local Pre-Commit Hook Integration:**
To run the Vault Sentinel automatically before every commit, add this configuration to your `.pre-commit-config.yaml` file:

~~~yaml
repos:
  - repo: local
    hooks:
      - id: gitgalaxy-vault-sentinel
        name: GitGalaxy Vault Sentinel
        entry: gitgalaxy check secrets .
        language: system
        pass_filenames: false
        always_run: true
~~~

(`gitgalaxy check secrets` takes one target, a directory or a file, so the hook scans the repository root rather than receiving the staged file list.)

**GitHub Actions Integration:**
The tools can run through the [GitGalaxy GitHub Action](https://github.com/marketplace/actions/gitgalaxy-scanner). By default the Action installs its hash-pinned release (`templates/requirements/`, v2.11.0 as of 2026-12-06). That release names the gate `supply-chain-firewall` and always passes (#8428). The example below sets `version` to v2.13.0, which the Action installs by exact pin without hash verification. The step fails the job when the gate counts a threat. `BLACKLISTED_IMPORTS` ships empty and `STRICT_IMPORT_MODE` is off, so configure them first or the step passes.

~~~yaml
name: GitGalaxy Import Policy Audit
on: [pull_request]

jobs:
  gitgalaxy-scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run GitGalaxy Import Policy Gate
        uses: squid-protocol/gitgalaxy@main
        with:
          tool: 'import-policy-gate'
          version: '2.13.0'
~~~
