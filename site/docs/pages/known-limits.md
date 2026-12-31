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

## Measurements are not predictions

The measurements describe how code is written. We tested whether they predict bugs, using about 3,550 snapshots from the history of curl and nDPI, a library that identifies network traffic. Once we knew a file's size, its structure did not help predict its bugs.

Two C projects cannot settle the question for all software. We have no evidence that a high value means a bug, and the reports do not claim that it does.
