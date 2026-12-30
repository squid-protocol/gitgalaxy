---
title: Running scans in CI
description: Run GitGalaxy on every push, and choose which findings should fail the build.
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
        if: always()
        with:
          name: gitgalaxy-reports
          path: reports/
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scan finished and no check failed. |
| 1 | A check failed, or the scan could not run. |
| 2 | The command was typed incorrectly. |

When a check fails, the log contains a line starting with `BUILD FAILED:`. If the code is 1 and that line is missing, the scan itself had a problem and some reports may be missing.

A single report can also fail to write while the scan exits with 0. If a later step needs a report, check that the file exists.

## What the secret check covers

The check matches patterns that look like keys and passwords. It reads only the files the scan includes. For example, `.ini` and `.toml` files are skipped, so a secret stored there is not reported.

`gitgalaxy check secrets` reads those files too, and hides the secret in its output. The `_sarif.json` report does not, so do not publish that file if a secret was found. [Reading a finding](page:reading-a-finding) covers both.
