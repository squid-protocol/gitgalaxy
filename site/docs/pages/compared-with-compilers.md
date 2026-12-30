---
title: Compared with compilers and parsers
description: What GitGalaxy misses next to tools that fully understand one language, and where it finds more.
---
**A link GitGalaxy shows is usually real. A missing link proves nothing.**

A compiler knows exactly which function a call reaches. GitGalaxy works it out from names and imports. That lets it read code that does not build, in many languages at once, but it misses some calls.

## Calls between functions

!links-table

*Found* is the share of the other tool's links that GitGalaxy also has. *Right* counts only the links GitGalaxy is confident about. Links to code outside the project are left out. If they are counted as mistakes, the lowest result is 93.4%, for Rust.

Most of these results come from one library per language. Python was measured on a set of sample files, against a tool that makes some mistakes of its own. On one complete project, Flask, GitGalaxy found 69.9% of the links instead of 86.5%.

**What this means for you:** the call graph is a reliable list of known callers, but not a complete one. If it shows no callers for a function, search for the function's name before you delete it.

## Finding functions

Tree-sitter is a widely used parser. We compared the two in 37 languages in December 2026. GitGalaxy found at least 99% of the functions in 25 of them, and at least 99% of what it reported was right in 25. The weakest results were for Kotlin (79% on both) and Apex (91% found, 81% right).

When both can read a file, Tree-sitter is usually the more precise. Across functions, classes and arguments it scored higher in 58 comparisons, and GitGalaxy in 23.

## Where a parser stops

A parser can lose its place when it meets syntax it does not know. In one 14,680-line file from the C# compiler, a newer C# pattern on line 5,198 stopped Tree-sitter from reporting any function after that point. GitGalaxy found 316 functions in the rest of the file.

When two tools disagree, we read the source to see which one is wrong. As of 24 December 2026, 210 of the 278 kinds of disagreement had been settled, and 68 were still open.
