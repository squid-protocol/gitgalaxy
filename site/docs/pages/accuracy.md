---
title: How accurate it is, and where it fits
description: GitGalaxy's call links compared with other analysis tools, and the kinds of program it reads well or poorly.
---
**A link GitGalaxy shows is usually real. A missing link proves nothing.**

## Calls between functions

We compared GitGalaxy's call links with those found by compiler-based tools in ten languages, mostly on one library per language. The figures are from December 2026.

| Question | Result across the ten languages |
|---|---|
| When GitGalaxy shows a link, is it right? | 93% to 100% of the links that could be checked were right |
| How many of the other tool's links does it find? | 55% to 98% |

So the call graph is a reliable list of known callers, but not a complete one. If it shows no callers for a function, search for the function's name before you delete it.

The [full results](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md) list each language separately.

## Where it works well

Ask one question about your program: can you follow a feature by reading the calls from one function to the next? If you can, expect a useful map.

| Kind of program | Fit |
|---|---|
| COBOL and CICS mainframe systems | Strong |
| Libraries, command-line tools and ordinary application code | Good |
| Business applications | Fair. The structure is visible, but the business rules are not |
| Applications built on a large framework, such as Spring, Django or Rails | Fair to poor. The framework makes many of the calls, so some code looks unused |
| Microservices and event-driven systems | Poor. They connect through addresses and message names, which the scan does not follow |
| Code that writes code, such as heavy macros | Poor. Much of the real program is never written down |

These ratings are our judgment, not a measured score.

## Measurements are not predictions

The measurements describe how code is written. We have not found that a file's measurements alone predict its bugs or vulnerabilities, so the reports do not claim it.
