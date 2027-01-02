# Security Policy

## Supported Versions
Only the latest release gets security fixes. When an advisory affects older releases, it says so.

| Version | Supported |
|---|---|
| Latest release | ✅ Gets security fixes |
| Anything older | ❌ Upgrade to the latest |

## Secrets in your code

**GitGalaxy does not guarantee that passwords, tokens, keys or personal data are removed from its output.** It hides the secrets it recognizes. That is a safety net, not a scrubbing tool.

- **Treat every report, database and log as being as sensitive as the code you scanned.** Share it only with people who may read that code.
- **If you need a guarantee,** remove secrets with a tool made for that before you scan, and search the output for your known secrets before you share it.
- **If a real secret is in your code, replace it,** even if the report hides it.

What we do:

- **Password files stay closed.** A scan does not open `.env`, `.netrc`, `.pgpass`, `.npmrc`, `.pypirc`, `.my.cnf`, `.htpasswd`, `.git-credentials`, private keys and key stores (`.pem`, `.key`, `.p12`, `.pfx`, `.jks`, `.keystore`, `.kdbx`, `.ovpn`), private SSH keys, Terraform variables and state (`.tfvars`, `.tfstate`), or the credential files of cloud, container and package tools (such as `.aws/credentials`, `.docker/config.json` and `.kube/config`) unless you add `--read-env-files`. The full list is in `gitgalaxy/security/password_files.py`. A `.p12`, `.pfx`, `.jks`, `.keystore` or `.kdbx` is still reported by its name alone. A `.pem`, `.key` or `.ovpn` can be public, so the scan names it in a warning and does not judge it. A Kubernetes `secrets.yaml` is scanned, so that `--fail-on-secrets` can check it. A required test, `tests/security_auditing/test_password_files_stay_closed.py`, fails if any part of a scan opens one. `gitgalaxy check secrets` is different: you run it to find secrets, so it may read such files. It never prints a secret it finds.
- **Nothing is uploaded.** A scan runs on your machine and sends your code nowhere. If you upload a report, for example from CI, that copy is yours to protect.
- **We publish what gets through.** [Known limits](https://gitgalaxy.io/docs/accuracy/known-limits/) lists the gaps we know of.

When we find that a release leaks secrets in a way we did not disclose, we will fix it, publish a security advisory that names the affected versions, and say what we tested and what we did not. We do this whether or not anyone has reported harm.

## Reporting a Vulnerability
A secret that reaches a report is a vulnerability. Please report it, with a made-up secret in place of the real one.

**Please do not open public GitHub issues for security vulnerabilities.**

If you discover a security flaw within GitGalaxy, please utilize GitHub's native **Private Vulnerability Reporting** feature via the "Security" tab of this repository. Alternatively, you can contact the maintainer directly. 

We aim to respond to valid reports within 48 hours, and a coordinated disclosure timeline will be established to ensure a patch is deployed before public release.
