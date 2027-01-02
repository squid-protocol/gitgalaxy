---
title: Known limits
description: The kinds of program GitGalaxy reads well or poorly, what it skips, and what its measurements cannot tell you.
---
GitGalaxy works best on programs where you can follow a feature by reading the calls from one function to the next.

| Kind of program | Fit |
|---|---|
| Mainframe systems in COBOL, CICS and JCL | Strong. Other mainframe languages are [less tested](page:results-by-language) |
| Libraries, command-line tools and ordinary application code | Good |
| Business applications | Fair. The structure is visible, but the business rules are not |
| Applications built on a large framework, such as Spring, Django, Rails or Express | Fair to poor. The framework makes many of the calls, so some code looks unused. In React, components used in JSX are linked, but event handlers are not |
| Microservices and event-driven systems | Poor. They connect through addresses and message names, which the scan does not follow |
| Code that writes code, such as heavy macros | Poor. Much of the real program is never written down |

These ratings are our judgment, based on small test programs and the results on this site. They are not a measured score.

## Missed calls

GitGalaxy finds 55% to 98% of the calls that a tool built for the language finds, depending on the language. When several functions share a name and it cannot tell which one is meant, it leaves the call out of the graph. Treat every count of callers as a minimum. The [comparison by language](page:compared-with-compilers) has the figures.

## Renamed functions

A keyword family counts the names it knows. If a project wraps a common function in one of its own, the count drops even though the program does the same work.

This happened in curl, a widely used network library. Between versions 8.17 and 8.18 its memory allocation count fell from 1,197 to 171. curl had not stopped allocating memory. It had started calling its own wrapper.

If a count falls sharply in one release and nothing else changes, look for a new helper function.

## Files it skips

The scan does not read notebooks (`.ipynb`), CUDA files (`.cu`), WGSL shaders, or settings files such as `.ini` and `.toml`. It also skips most code files with very long lines near the top, which are usually generated. The `_audit.json` report lists skipped files with the reason.

Copied-in code is skipped as well. The scan leaves out folders such as `vendor/`, `third_party/` and `node_modules/`, and that includes the security checks. The `_audit.json` report lists what was left out (before v2.14.1, only when the folder you scan is a Git repository). Add `--include-vendor` to read `vendor/` and `third_party/`. There is no option for `node_modules/`.

## Secrets that can reach a report

From v2.14.2, GitGalaxy writes `[REDACTED]` in place of the secrets it recognizes. No tool can recognize every password a person might write down, so treat this as a safety net. v2.14.3 recognizes many more: passwords in sentences and example commands, and those defined in a settings file the scan leaves out, such as an `.ini`.

We test this with made-up secrets. For v2.14.3, a separate AI agent that had not seen the rules wrote a set of 163, and we scored it once. In real scans, 9 of them could be read in some output, against 15 with v2.14.2. Most never reach an output in any version, so we also ran the rules over the full text of every file: 27 stayed readable, against 69. The set was made to be hard, so this is not the rate to expect in your code. These can still get through:

- A password from a `.env` or similar file that is repeated in your code or comments in a form the scan does not recognize. A scan does not open those files unless you add `--read-env-files`, which lets it learn their passwords and hide the copies.
- A plain word in a sentence, such as "the password is" followed by an ordinary English word. Hiding it would mean hiding ordinary words everywhere.
- A password in a comment or a command with nothing near it that says what it is.
- A password with nothing near it that says so, such as a bare value passed to a `CALL`, or an SQL `INSERT` that does not name its columns.
- A folder or file whose name is a password. Tokens with a known format are hidden in names too.
- A password that could be a name in the code, such as `Harbor9Kite`, if a function, file or import also has that name. It is still hidden in comments and other text.
- Files the COBOL translator writes. They hold the program's own literals.
- Lines `gitgalaxy logs search` prints or saves to a file. It shows the log as it is.
- Personal data, such as a card number or a social security number in a comment.
- A password that only another file defines, in the output of `change`, `evolution` and `check apis`. These commands look at one text at a time.
- Reports and databases that v2.14.2 or earlier made. Delete them.

**Hidden does not mean reported.** `check secrets` and `scan --fail-on-secrets` report fewer kinds of secret than the reports hide. A build can pass while a password is hidden in its report.

The scan can also hide text that only looks like a secret. So share a report only with people who may read the code, and replace a real secret even if the report hides it.

## Measurements are not predictions

The measurements describe how code is written. We tested whether they predict bugs, using about 3,550 snapshots from the history of curl and nDPI, a library that identifies network traffic. Once we knew a file's size, its structure did not help predict its bugs.

Two C projects cannot settle the question for all software. We have no evidence that a high value means a bug, and the reports do not claim that it does.
