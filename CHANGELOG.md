# Changelog

## Unreleased

- **Security: a scan leaves private key files closed too.** `.pem`, `.key`, `.ovpn`, `.p12`, `.pfx`, `.jks`, `.keystore` and `.kdbx` files are not opened unless you add `--read-env-files`. In v2.14.4 a scan opened them to tell a private key from a public certificate. **This can let a build pass that used to fail:** `scan --fail-on-secrets` no longer fails on a private key in a `.pem`, `.key` or `.ovpn`, and prints a warning that names files it left closed. The other types still fail by their name. `gitgalaxy check secrets` still reads them all.
- **Changed: shorter passwords in quotes now fail a build.** `check secrets` and `scan --fail-on-secrets` missed a password under 16 characters, such as the one in `db_password = "..."`. They now fail on one of 8 or more characters that mixes letters and digits. **This can fail a build that used to pass.** Files under `tests/` are still excused. Passwords made only of letters, and short tokens and keys, are still not caught.
- **Fixed: a public certificate is no longer reported as a secret.** `check secrets`, `--fail-on-secrets` and the secrets score counted one. A private key still counts.

## v2.14.4 (2027-01-02)

Fixes a mistake in v2.14.3 that hid some program names, keeps more credential files closed, and adds links between mainframe programs.

- **Fixed: v2.14.3 hid some program names as if they were passwords.** A name with letters and digits near a word like "signon" was taken for a password and hidden in every report, such as `COSGN00C` in AWS CardDemo. A name that belongs to a scanned file or a CICS program definition now stays. A value written as a password is still hidden everywhere.
- **Security: a scan leaves more credential files closed.** Private SSH keys, Terraform variables and state (`.tfvars`, `.tfstate`), service account keys, and files such as `.aws/credentials`, `.docker/config.json` and `.kube/config` now stay closed unless you add `--read-env-files`. **This can let a build pass that used to fail:** `scan --fail-on-secrets` no longer looks inside them, and prints a warning that names files it left closed. A Kubernetes `secrets.yaml` is still checked.
- **Added: links between mainframe programs that a scan used to miss.** A scan now follows a CICS transfer or a `CALL` through a field or a menu table, and links programs to their screens and CSD decks to their programs. In the database these are the link kinds `possible`, `screen` and `csd`. **Importance and blast-radius numbers change for mainframe code.**
- **Changed: five more build and dependency folders are skipped:** `site-packages`, `elm-stuff`, `_deps`, `cdk.out` and `storybook-static`.
- **Changed: counts and scores can differ from v2.14.3 on the same code.** Rules for type conversions and a few risky calls were corrected in several languages.
- **Fixed: very large files scan faster.**

## v2.14.3 (2027-01-01)

A security release. After v2.14.2, seven AI agents tried to get made-up passwords past the redaction, and some got through. Upgrade, then delete the reports and databases older versions made. [Known limits](https://gitgalaxy.io/docs/accuracy/known-limits/) lists what can still get through.

- **Security: passwords people write in words are hidden.** Examples are "log in as admin with password ...", `ops / ...`, a table of logins, and an example command such as `sqlcmd -P ...`. So are passwords passed to a login call or compared in code, about 50 more token formats, session cookies, password hashes, and more mainframe logon statements.
- **Security: a scan no longer opens password files.** Earlier versions opened `.env`, `.netrc`, `.pypirc` and similar files during a scan. Now they stay closed unless you add `--read-env-files`, and a test fails if any part of a scan opens one. **This can let a build pass that used to fail:** `scan --fail-on-secrets` no longer looks inside files such as `.env.staging`. `gitgalaxy check secrets` still does.
- **Security: passwords defined in settings files the scan leaves out are hidden too.** A comment that repeats a password from an `.ini` or a notebook used to show it. The scan now reads such small files only to learn what to hide. With `--read-env-files` it does the same for password files and for settings files Git ignores.
- **Security: code no longer ends up in a function's description.** In Python, Ruby, MATLAB and Elixir, a function that started with a `#` or `%` comment had the lines of code after it stored as its description.
- **Security: `activity` hides secrets, and a comment after a package in `requirements.txt` no longer reaches the SBOM.**
- **Fixed: ordinary text that was hidden by mistake**, such as `USING DB2`, `INTERVAL(90)` and `base32-encoded`.
- **Unchanged: which kinds of secret fail a build.** `check secrets` and `scan --fail-on-secrets` recognize the same ones as v2.14.2.
- **Changed: counts and scores can differ from v2.14.2 on the same code.** Rules were corrected for several kinds of keyword and call, in many languages.
- **Changed: without a license key, a scan no longer waits five seconds.** It prints a two-line notice and runs.

## v2.14.2 (2026-12-31)

A security release: v2.14.1 and earlier could still write secrets from the scanned code into their reports, databases and scan log. Upgrade, then delete the reports and databases older versions made. The [release page](https://github.com/squid-protocol/gitgalaxy/releases/tag/v2.14.2) has the details, and [Known limits](https://gitgalaxy.io/docs/accuracy/known-limits/) lists what can still get through.

- **Security: secrets are hidden in every output.** The scan now collects the secrets of each file and replaces them everywhere it writes: all reports, both databases, the log, and the `change`, `evolution`, `check apis` and `logs pii` output. More kinds of password, token and key are recognized, in more languages and settings formats. The same secret gets the same mark, such as `[REDACTED]#1`, so you can still see where it is reused.
- **Security: a password with an unescaped `/` in an address now fails `scan --fail-on-secrets`.** Before, it was missed. A build that passed may now fail.
- **Security: a database made by an older version gets a warning.** It may still hold secrets in the rows of earlier commits. Delete it and scan again.
- **Changed: the COBOL translator refuses a database with hidden values.** A program needs its true literals, so `--galaxy-db` with such a database stops with a message. Let the translator make its own scan. Its output holds the program's literals, secrets included, and it warns when it finds any.
- **Fixed: stopping a scan of a zip file removes the unpacked code** and ends its worker processes.
- **Fixed: `logs pii` masks card numbers written in groups, American Express numbers, and numbers next to a letter outside the English alphabet.**
- **Changed: scans use about 7% to 12% more processor time**, measured on 1,201 files.

## v2.14.1 (2026-12-31)

A security release: v2.14.0 and earlier could copy the secrets they found into their own reports. Upgrade, then delete the reports and databases older versions made. Scanning again into the same folder does not clear old secrets from `_master.db`. Rescan before you compare with v2.14.0, because some counts moved. The [release page](https://github.com/squid-protocol/gitgalaxy/releases/tag/v2.14.1) has the details.

- **Security: some secrets no longer reach the reports.** (Corrected after release: this first said that none do. v2.14.2 has the fuller fix.) A secret in a comment was copied into the architecture brief and both databases, and SARIF showed the text of every secret. They now say `[REDACTED]`, with the same file and line (#12620). SARIF results that were compared by message text will look new once.
- **Security: a password in a dependency address is caught and hidden.** An address such as `https://user:password@host` in a manifest now fails `scan --fail-on-secrets` and `check secrets`, and is hidden in the SBOM and the log. A user name alone or a variable does not count (#12621).
- **Security: every hardcoded secret gets its own SARIF result.** A file used to show at most three. Other rules still show up to three different examples per file, and now say how many matches there are (#12623).
- **Security: folders that were not read are named.** `check secrets` lists them and takes `--include-vendor`, and `_audit.json` lists them for a folder that is not a Git repository (#12622).
- **Changed: the time-blindness grade and the clock card are hidden.** v2.14.0 showed both in the audit JSON and the AI brief before they had been checked against repositories whose behaviour is known. Do not rely on them in v2.14.0 output. Each returns when it passes that test (#11526). The databases still hold the columns, unvalidated.
- **Changed: resource limits and dispatch roles are hidden too.** These are the timeouts, pools and queues, and the event loops and handlers, that v2.14.0 listed. In a hand check of 40 rows of each, 33 were right, below the 36 needed (#11526). The databases still hold the rows.
- **Changed: keyword counts moved.** `state_mutation` finds more writes in Python, Kotlin, Scala and Julia. `panics_and_aborts` finds more ending calls in Java, Kotlin, C#, Go and C. `safety` finds more forms in C, C++, Ruby, PHP, Kotlin and Swift, and `ipc_rpc_bridges` in Rust, C#, PHP, Swift, TypeScript, JavaScript, Go, embedded Python and Objective-C. `memory_alloc` changed in C, C++, Go, JavaScript, TypeScript and Rust, and `bitwise_ops` in six smaller languages (#12170).
- **Changed: more calls are linked.** Kotlin infix calls, Go generic calls, Swift macros, more PowerShell command forms, and a Zig file's own methods (#12187, #11127).
- **Fixed: starting a timer is no longer reported as sleeping while holding a lock** (#12603). Objective-C still has this fault.
- **Fixed: a very large generated file no longer runs past the time limit** because of repeated name searches (#12614).
- **Fixed: JCL in-stream data sent to a procedure without a step name now replaces the data of the step IBM's rules give it.** Before, the procedure's own data ran. Data that asks for symbol substitution is refused by name (#10086).

## v2.14.0 (2026-12-30)

Rescan before you compare with v2.13.0: function, class and signal counts and archetype labels all moved. The [release page](https://github.com/squid-protocol/gitgalaxy/releases/tag/v2.14.0) lists the count changes by language, with the measurements and their limits.

- **Breaking: one command, `gitgalaxy`.** Every other command is removed, with no alias, so scripts and CI jobs that call an old name fail until they are changed. The rename itself changes no flags, output formats or exit codes (#12084).

  | Old | New |
  |---|---|
  | `galaxyscope`, `blast` | `gitgalaxy scan` |
  | `gitgalaxy libsurface` | `gitgalaxy libraries` |
  | `vault-sentinel` | `gitgalaxy check secrets` |
  | `xray-inspector` | `gitgalaxy check binaries` |
  | `import-policy-gate` | `gitgalaxy check imports` |
  | `api-network-map` | `gitgalaxy check apis` |
  | `pii-leak-hunter` | `gitgalaxy logs pii` |
  | `terabyte-log-scanner` | `gitgalaxy logs search` |
  | `cobol-to-java` | `gitgalaxy cobol to-java` |
  | `cobol-refractor` | `gitgalaxy cobol refractor` |
  | `batch-test-harness` | `gitgalaxy cobol test-batch` |
  | `cobol-<name>` | `gitgalaxy cobol <name>` |

  The `.galaxyscope.yaml` file, `galaxyscope:ignore` comments, the `gitgalaxy.galaxyscope` module and every database and JSON key keep their names. The GitHub Action still takes the old `tool:` names for the release it pins.

  The log tools' import path moved too, from `gitgalaxy.tools.terabyte_log_scanning` to `gitgalaxy.tools.log_scanning` (#10472).
- **Breaking: the `--max-risk-exposure` gate is removed.** It failed a build on the highest of a file's surface scores, which measure what code contains and do not predict risk (#2991). A command that still passes the flag exits 2, and a config file that still sets `max-risk-exposure` exits 1 and names the key. `--fail-on-secrets` and `--max-systemic-threat` stay. The brief no longer uses the old "Risk Exposure" names. Database columns and JSON keys keep theirs.
- **Breaking: a default scan no longer writes `<stem>_gpu.json`.** The 3D viewer's file is now opt-in with `--emit-gpu`, or `emit-gpu: true` in `.galaxyscope.yaml`. `--gpu-only` still writes it alone (#11655).
- **Changed: keyword rules in most languages.** Test cases written by a model that had not seen the rules drove changes to most keyword families, and twelve owner rulings moved forms between families: loop jumps left `branch`, a script's plain exit left `panics_and_aborts`, text to bytes is `explicit_casts`, and `rce_funnel` hits count once instead of 50 times (#12170, #12484).
- **New: `gitgalaxy evolution REPO`** writes a one-page history of a repository from Git alone (#8716).
- **New: unreferenced functions.** A scan lists functions nothing in the repository refers to, and `risk_dead_code` is now computed from them instead of from commented-out code (#3266).
- **New: how a repository handles time.** The brief gains a section on timeouts, retries and waiting, with a time-blindness grade per file and per repository, and the databases gain matching tables and columns (#11518).
- **New: `gitgalaxy calls SCAN_DB FUNCTION`.** From a finished scan, it lists who calls a function and what it calls, two calls out, with the neighbours in other files first. Measured on later fixes in eight repositories, it found changes in other files 2.5 to 22 times as often as random functions of the same directory, and still missed 73% to 93% of them, so read the function's own file first (`docs/wiki/08-30-call-neighbourhood.md`, #8955).
- **New: `gitgalaxy scan --include-vendor`** scans the third-party folders a normal scan leaves out (#11132).
- **New: `gitgalaxy similar`** builds a reference file from one scan and finds functions in another that nearly match it or stand out from similar ones (#11183).
- **Fixed: a slow JavaScript scan.** A JavaScript step ran a slow search, each worker walked the whole Git history again, and long lines were re-read for every rule (#11020). Against v2.13.0, the median of three database-only scans went from 107 s to 43 s on React and from 21.4 s to 20.0 s on curl. MicroPython got slower, from 30.0 s to 33.5 s. Seven React files dropped for time are read again.
- **Changed: archetype labels.** The models were retrained on 766 repositories (#11037).
- **Changed: two ratios.** A function's `control_flow_ratio` divides by coding lines and can exceed 1 (#11698). `encapsulation_ratio` is NULL in languages with no rule for globals, where it used to read 1.0 (#11893).
- **Changed: the default generated Java** uses Spring beans and ports (#11208) and folds single-use paragraphs into their caller (#11799).
- **Fixed: C functions that share a name with a macro are no longer dropped.** A function defined in a file that also has a macro of the same name was missing from the scan. Counts can rise: curl gained 6 functions and SQLite 17, and neither lost any (#11839).

## v2.13.0 (2026-12-06)

- **Renamed: supply-chain firewall is now the import policy gate.** The tool gates the repository's own imports against block/allow lists plus one secrets-risk score; it does not read installed dependencies or install scripts. The `supply-chain-firewall` command, `tool: supply-chain-firewall` in the GitHub Action, the `FIREWALL_*` config keys (now `IMPORT_GATE_*`) and `ecosystem_audits.firewall` (now `ecosystem_audits.import_policy_gate`) are removed with no alias. No behaviour change (#8623).

## v2.12.0 (2026-11-04)

- **Breaking: the minimum Python is now 3.11.** Python 3.9 and 3.10 are no longer supported (`requires-python = ">=3.11"`), so `pip install` on those versions is refused. 3.9 reached end of life in October 2025 and 3.10 follows in October 2026. CI runs 3.11 and 3.12, and the pre-3.11 compatibility shims are gone. Upgrade the interpreter before upgrading GitGalaxy (#3322). Measured on one engine commit (`phase_ab.py`, two runs of 3 rounds, A-vs-A control): scan wall time was lower on 3.11 than on 3.9 on three of four repos in both runs (6.5-14.8%), with curl flipping sign between runs, and the per-rule CPU sums, slicers included, moved no more than the control does, so no per-rule gain is claimed (`docs/perf_speed_testing.md`).
