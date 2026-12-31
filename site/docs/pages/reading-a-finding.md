---
title: Reading a finding
description: Where the findings are, what each part means, and how to decide what to do.
---
Findings are in the file ending in `_sarif.json`. SARIF is a standard format, so many editors and code-scanning tools can open it. To write only that file:

```bash
gitgalaxy scan path/to/repository --sarif-only
```

**Handle this file with care.** It shows where your secrets are. From v2.14.2, GitGalaxy writes `[REDACTED]` in place of the secrets it recognizes, here and in the other reports, the databases and the scan log. [Some can still get through](page:known-limits). In v2.14.1 many more did, and in v2.14.0 and earlier this report contains the text of every secret it lists. Delete the reports and databases an older version made: scanning again into the same folder does not clear old secrets from `_master.db`.

## The parts of a finding

| Part | What it tells you |
|---|---|
| Rule | Which pattern matched, such as `GG-SAST-HARDCODED_SECRETS` |
| Level | `error` for secrets and for text run as code, such as `eval`, `warning` for everything else |
| Location | The file and line, and usually the column |
| Message | The text that matched. A secret in it is replaced by `[REDACTED]`, followed by a number in some places. The same number means the same secret |

The level depends only on the rule. It does not mean the scan checked how serious this case is.

## Deciding what to do

Open the line and ask three questions:

1. **Is it what the rule says it is?** A long string next to the word "token" may be an identifier, not a secret.
2. **Does it matter here?** A certificate check turned off in a test is not the same as one turned off in production.
3. **Can someone outside control it?** The scan does not trace where a value comes from, so this one is yours to answer.

If a secret is real, replace it with a new one first, then remove it from the code. Deleting the line is not enough, because the old value is still in the repository's history.

The report lists every secret it finds, up to 500 per file. Before v2.14.1 it listed at most three per file.

## Checking only for secrets

```bash
gitgalaxy check secrets path/to/repository
```

This is a better choice than a full scan for a commit hook or a CI job:

- It hides the secret in its output.
- It reads files the scan skips, such as `.toml`.
- It reports key files such as `.env` and `id_rsa` by name. A normal scan's `_sarif.json` does not list them.

It exits with code 1 if it finds something. By default, secrets in a `tests/` folder are listed but do not fail the check. It does not read `vendor/` or `node_modules/`, and from v2.14.1 it names the folders it left out. Add `--include-vendor` to read `vendor/` and `third_party/`.

To stop a build on secrets during a normal scan, see [Running scans in CI](page:ci-checks).
