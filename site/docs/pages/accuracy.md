---
title: How accurate it is
description: GitGalaxy's call links compared with compiler-based tools in ten languages, and what a missing link means.
---
**A link GitGalaxy shows is usually real. A missing link proves nothing.**

## Calls between functions

We compared GitGalaxy's call links with those found by compiler-based tools in ten languages, mostly on one library per language. The figures are from December 2026.

| Question | Result across the ten languages |
|---|---|
| When GitGalaxy shows a link, is it right? | 93% to 100% of the links that could be checked were right |
| How many of the other tool's links does it find? | 55% to 98% |

So the call graph is a reliable list of known callers, but not a complete one. If it shows no callers for a function, search for the function's name before you delete it.

Results depend on the language and the project. The [full results](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md) list each language separately.

## Code that does not parse

GitGalaxy keeps reading when it meets a syntax error. Results are less accurate around the broken section.

## Measurements are not predictions

The measurements describe how code is written. We have not found that a file's measurements alone predict its bugs or vulnerabilities, so the reports do not claim it.
