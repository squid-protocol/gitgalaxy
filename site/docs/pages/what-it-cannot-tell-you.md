---
title: What the security checks miss
description: What the security checks miss, and which other tools you still need.
---
**A clean result does not mean the code is safe.** The scan matches patterns in text. It does not run the program, follow data through it, or look up known vulnerabilities.

## Similar code, different results

We scanned a Python file containing each of these lines:

| Code | Reported? |
|---|---|
| `eval("1 + 1")` | Yes |
| `eval(text)` | No |
| `importlib.import_module(name)` | Yes |
| `subprocess.run(cmd, shell=True)` | No |
| `pickle.loads(blob)` | No |
| `db_password = "C0rrect-Horse-Battery!"` | Yes |
| `password = "Zk82hsQpLw"` | Not in the report. `--fail-on-secrets` and `gitgalaxy check secrets` do fail on it |
| `password = "hunter2"` | No. Passwords under 8 characters are not reported |
| An SQL query built by joining strings | Only as a database call. The unsafe joining is not noticed |

Several of the missed lines are more dangerous than the ones it caught. Other languages have gaps like these too.

## What we have not measured

We test the checks on examples we planted ourselves. That shows each check matches the pattern it was written for. We have not measured how many real problems they catch, or how often they raise a false alarm on real projects.

GitGalaxy does not detect malware. Some patterns it reports, such as hidden text or a file that copies itself, also appear in malicious code, but they appear in harmless code too.

## What to use with it

| To find | Use |
|---|---|
| Known vulnerabilities in your dependencies | A dependency scanner. GitGalaxy can list the dependencies with `--sbom-only`, but it does not look them up |
| More of the dangerous calls in your language | A pattern scanner made for security, such as Semgrep, or Bandit for Python |
| User input that reaches a dangerous call | A tool that traces data flow, such as CodeQL |
| Secrets in older commits | A secret scanner that reads the repository's history, such as gitleaks |
| Problems that appear only while the program runs | Testing the running application |

GitGalaxy adds a quick first look at code in many languages, including code that does not build. It does not replace these tools.
