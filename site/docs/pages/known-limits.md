---
title: Known limits
description: The kinds of program GitGalaxy reads well or poorly, what it skips, and what its measurements cannot tell you.
---
Ask one question about your program: can you follow a feature by reading the calls from one function to the next? If you can, expect a useful map.

| Kind of program | Fit |
|---|---|
| COBOL and CICS mainframe systems | Strong |
| Libraries, command-line tools and ordinary application code | Good |
| Business applications | Fair. The structure is visible, but the business rules are not |
| Applications built on a large framework, such as Spring, Django or Rails | Fair to poor. The framework makes many of the calls, so some code looks unused |
| Microservices and event-driven systems | Poor. They connect through addresses and message names, which the scan does not follow |
| Code that writes code, such as heavy macros | Poor. Much of the real program is never written down |

These ratings are our judgment, based on small test programs and the results on this site. They are not a measured score.

## Missed calls

GitGalaxy finds 55% to 98% of the calls a compiler-based tool finds, depending on the language. When several functions share a name and it cannot tell which one is meant, it leaves the call unlinked. Treat every count of callers as a minimum. The [comparison by language](page:compared-with-compilers) has the figures.

## Renamed functions

A keyword family counts the names it knows. If a project wraps a common function in one of its own, the count drops even though the program does the same work.

This happened in curl, a widely used network library. Between versions 8.17 and 8.18 its memory allocation count fell from 1,197 to 171. curl had not stopped allocating memory. It had started calling its own wrapper.

If a count falls sharply in one release and nothing else changes, look for a new helper function.

## Files it skips

The scan does not read notebooks (`.ipynb`), CUDA files (`.cu`), WGSL shaders, or settings files such as `.ini` and `.toml`. It also skips most code files with very long lines near the top, which are usually generated. Skipped files are listed, with the reason, in the `_audit.json` report.

## Measurements are not predictions

The measurements describe how code is written. We tested whether they predict bugs, using about 3,550 snapshots from the history of curl and nDPI. A file's structure told us nothing beyond what its size already did.

Two C projects cannot settle the question for all software, but we have no evidence that a high value means a bug, so the reports do not claim it.
