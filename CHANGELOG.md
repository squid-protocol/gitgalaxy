# Changelog

## Unreleased

- **Breaking: one command, `gitgalaxy`.** Every other command is removed, with no alias, so scripts and CI jobs that call an old name fail until they are changed. Flags, outputs and exit codes are the same (#12084).

  | Old | New |
  |---|---|
  | `galaxyscope`, `blast` | `gitgalaxy scan` |
  | `gitgalaxy neighbourhood` | `gitgalaxy calls` |
  | `gitgalaxy libsurface` | `gitgalaxy libraries` |
  | `gitgalaxy blast` | `gitgalaxy similar` |
  | `vault-sentinel` | `gitgalaxy check secrets` |
  | `xray-inspector` | `gitgalaxy check binaries` |
  | `import-policy-gate` | `gitgalaxy check imports` |
  | `api-network-map` | `gitgalaxy check apis` |
  | `pii-leak-hunter` | `gitgalaxy logs pii` |
  | `log-scanner`, `terabyte-log-scanner` | `gitgalaxy logs search` |
  | `cobol-to-java` | `gitgalaxy cobol to-java` |
  | `cobol-refractor` | `gitgalaxy cobol refractor` |
  | `batch-test-harness` | `gitgalaxy cobol test-batch` |
  | `cobol-<name>` | `gitgalaxy cobol <name>` |

  The `.galaxyscope.yaml` file, `galaxyscope:ignore` comments, the `gitgalaxy.galaxyscope` module and every database and JSON key keep their names. The GitHub Action still takes the old `tool:` names for the release it pins.
- **Security: reports no longer contain the secrets they find.** A secret in a comment was copied into the architecture brief and both databases, and SARIF showed the text of every secret. They now say `[REDACTED]`, with the same file and line (#12620). SARIF results that were compared by message text will look new once.
- **Security: a password in a dependency address is caught and hidden.** An address such as `https://user:password@host` in a manifest now fails `scan --fail-on-secrets` and `check secrets`, and is hidden in the SBOM and the log. A user name alone or a variable does not count (#12621).
- **Security: every hardcoded secret gets its own SARIF result.** A file used to show at most three. Other rules still show up to three different examples per file, and now say how many matches there are (#12623).
- **Security: folders that were not read are named.** `check secrets` lists them and takes `--include-vendor`, and `_audit.json` lists them for a folder that is not a Git repository (#12622).

## v2.14.0 (2026-12-24)

Rescan before you compare with v2.13.0: function, class and signal counts and archetype labels all moved. The [release page](https://github.com/squid-protocol/gitgalaxy/releases/tag/v2.14.0) lists the count changes by language, with the measurements and their limits.

- **New: `gitgalaxy neighbourhood SCAN_DB FUNCTION`.** From a finished scan, it lists who calls a function and what it calls, two calls out, with the neighbours in other files first. Measured on later fixes in eight repositories, it found changes in other files 2.5 to 22 times as often as random functions of the same directory, and still missed 73% to 93% of them, so read the function's own file first (`docs/wiki/08-30-call-neighbourhood.md`, #8955).
- **New: `galaxyscope --include-vendor`** scans the third-party folders a normal scan leaves out (#11132).
- **New: `gitgalaxy blast`** builds a reference file from one scan and finds functions in another that nearly match it or stand out from similar ones (#11183).
- **Fixed: scans are faster than in v2.13.0.** Each worker walked the whole Git history again, a JavaScript step ran a slow search, and long lines were re-read for every rule. React went from 100 s to 35 s, and seven files dropped for time are read again. After the fix, four test repositories still took 1.2 to 1.5 times as long as in early November (#11020).
- **Renamed: `terabyte-log-scanner` is now `log-scanner`.** The old command prints a notice and will be removed in a future release. The import path is now `gitgalaxy.tools.log_scanning` (#10472).
- **Changed: archetype labels.** The models were retrained on 766 repositories (#11037).
- **Changed: two ratios.** A function's `control_flow_ratio` divides by coding lines and can exceed 1 (#11698). `encapsulation_ratio` is NULL in languages with no rule for globals, where it used to read 1.0 (#11893).
- **Changed: the default generated Java** uses Spring beans and ports (#11208) and folds single-use paragraphs into their caller (#11799).
- **Fixed: C functions that share a name with a macro are no longer dropped.** A function defined in a file that also has a macro of the same name was missing from the scan. Counts can rise: curl gained 6 functions and SQLite 17, and neither lost any (#11839).

## v2.13.0 (2026-12-06)

- **Renamed: supply-chain firewall is now the import policy gate.** The tool gates the repository's own imports against block/allow lists plus one secrets-risk score; it does not read installed dependencies or install scripts. The `supply-chain-firewall` command, `tool: supply-chain-firewall` in the GitHub Action, the `FIREWALL_*` config keys (now `IMPORT_GATE_*`) and `ecosystem_audits.firewall` (now `ecosystem_audits.import_policy_gate`) are removed with no alias. No behaviour change (#8623).

## v2.12.0 (2026-11-04)

- **Breaking: the minimum Python is now 3.11.** Python 3.9 and 3.10 are no longer supported (`requires-python = ">=3.11"`), so `pip install` on those versions is refused. 3.9 reached end of life in October 2025 and 3.10 follows in October 2026. CI runs 3.11 and 3.12, and the pre-3.11 compatibility shims are gone. Upgrade the interpreter before upgrading GitGalaxy (#3322). Measured on one engine commit (`phase_ab.py`, two runs of 3 rounds, A-vs-A control): scan wall time was lower on 3.11 than on 3.9 on three of four repos in both runs (6.5-14.8%), with curl flipping sign between runs, and the per-rule CPU sums, slicers included, moved no more than the control does, so no per-rule gain is claimed (`docs/perf_speed_testing.md`).
