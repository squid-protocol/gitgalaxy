---
title: Reading a finding
description: Where the findings are, what each part means, and how to decide what to do.
---
Findings are in the file ending in `_sarif.json`. SARIF is a standard format, so many editors and code-scanning tools can open it. To write only that file:

```bash
gitgalaxy scan path/to/repository --sarif-only
```

**Handle this file with care.** In v2.14.0 it contains the matched text, so if the scan finds a password, the password is in the file. A secret written in a comment can also appear in the architecture brief and the databases.

## The parts of a finding

| Part | What it tells you |
|---|---|
| Rule | Which pattern matched, such as `GG-SAST-HARDCODED_SECRETS` |
| Level | `error` for secrets and for text run as code, such as `eval`, `warning` for everything else |
| Location | The file and line, and usually the column |
| Message | The text that matched |

The level depends only on the rule. It does not mean the scan checked how serious this case is.

## Deciding what to do

Open the line and ask three questions:

1. **Is it what the rule says it is?** A long string next to the word "token" may be an identifier, not a secret.
2. **Does it matter here?** A certificate check turned off in a test is not the same as one turned off in production.
3. **Can someone outside control it?** The scan does not trace where a value comes from, so this one is yours to answer.

If a secret is real, replace it with a new one first, then remove it from the code. Deleting the line is not enough, because the old value is still in the repository's history.

In v2.14.0 the report shows at most three different secrets per file, so scan again after you fix them.

## Checking only for secrets

```bash
gitgalaxy check secrets path/to/repository
```

This is a better choice than a full scan for a commit hook or a CI job:

- It hides the secret in its output.
- It reads files the scan skips, such as `.toml`.
- It reports key files such as `.env` and `id_rsa` by name. A normal scan's `_sarif.json` does not list them.

It exits with code 1 if it finds something. By default, secrets in a `tests/` folder are listed but do not fail the check. It does not read `vendor/` or `node_modules/`.

To stop a build on secrets during a normal scan, see [Running scans in CI](page:ci-checks).
