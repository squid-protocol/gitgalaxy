---
title: Running scans in CI
description: Run GitGalaxy in continuous integration (CI) on every push, and choose which findings should fail the build.
---
A scan does not fail a build unless you ask it to. To stop hardcoded secrets from being merged, add one option:

```bash
gitgalaxy scan . --fail-on-secrets --output reports/
```

If a secret is found, the command still writes every report, then exits with code 1.

## GitHub Actions

```yaml
name: GitGalaxy
on: [push, pull_request]

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install gitgalaxy
      - run: gitgalaxy scan . --fail-on-secrets --output reports/
      - uses: actions/upload-artifact@v4
        with:
          name: gitgalaxy-reports
          path: |
            reports/
            !reports/*_sarif.json
            !reports/*_sbom.json
```

**This uploads the reports only when the check passes.** Keep it that way. Even then, a report can hold a secret. From v2.14.2, GitGalaxy writes `[REDACTED]` in place of the secrets it recognizes, but [some can still get through](page:known-limits), and a passing check does not prove there are none. Upload reports only where everyone who can open them may also read the code. Version 2.14.1 and earlier copied many more secrets into the reports, so upgrade first, and delete reports and databases that an older version made.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scan finished and no check failed. |
| 1 | A check failed, or the scan could not run. |
| 2 | The command was typed incorrectly. |

When a check fails, the log contains a line starting with `BUILD FAILED:`. If the code is 1 and that line is missing, the scan itself had a problem and some reports may be missing.

A single report can also fail to write while the scan exits with 0. If a later step needs a report, check that the file exists.

## What the secret check covers

The check matches patterns that look like keys and passwords. It reads only the files the scan includes. For example, `.ini` and `.toml` files are skipped, so a secret stored there is not reported. Copied-in code in folders such as `vendor/` and `node_modules/` is skipped too. Password files such as `.env`, `.tfvars`, `.pem` and `.aws/credentials` are not opened unless you add `--read-env-files`. Add `--include-vendor` to read `vendor/` and `third_party/`; there is no option for `node_modules/`.

A secret in a `tests/` folder fails this check.

`gitgalaxy check secrets` is a separate command. It reads settings files and most password files, since finding secrets is its job. It hides the secret in its output, and lists secrets in `tests/` without failing. It also skips `vendor/` and `node_modules/`. [Reading a finding](page:reading-a-finding) shows how to use it.
