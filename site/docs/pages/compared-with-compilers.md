---
title: Compared with compilers and parsers
description: What GitGalaxy misses next to tools that fully understand one language, and where it finds more.
---
**In the 11 languages below, most links GitGalaxy shows are real, but it misses between 2% and 45% of them.**

A compiler can work out most calls exactly, because it knows the type of every value. GitGalaxy works from names and imports. That lets it read code that does not build, in many languages at once, but it misses some calls.

## Calls between functions

!links-table

*Found* is the share of the other tool's links that GitGalaxy also has. *Right* counts only the links GitGalaxy is confident about.

**What the figures leave out:**

- **Links the other tool cannot judge.** They count neither for nor against. In PHP that was 36% of GitGalaxy's confident links when we measured it.
- **Calls that really go to outside code.** Counting those links as mistakes lowers the worst *Right* figure to 93.4%, for Rust.
- **Some of the hardest calls.** In C, for example, the other tool does not follow function pointers, so they are not in the test.

**Python is measured differently.** Its 86.5% also counts decorators and functions passed as values, and drops 196 links that we judged to be the other tool's mistakes. With those left in, it is 81.8%. The figure comes from a set of sample files. On one complete project, Flask, GitGalaxy found 69.9%.

Most of the other results come from one library per language.

Use the call graph as a list of known callers. If it shows none for a function, search for the function's name before you delete it.

## Finding functions

Tree-sitter is a widely used parser. We compared the two in 38 languages in December 2026. GitGalaxy found at least 99% of the functions in 26 of them, and at least 99% of what it reported was right in 26. The weakest results were for Kotlin (79% on both) and Apex (91% found, 81% right).

When both can read a file, Tree-sitter is usually the more precise. Across functions, classes and parameters it scored higher in 58 comparisons, and GitGalaxy in 23, as of 22 December 2026. The test favors Tree-sitter in one way, because for most languages the list of right answers starts from its own reading.

## Where a parser stops

A parser can lose its place when it meets syntax it does not know. Tree-sitter usually recovers within a few lines, but not always. In one 14,680-line file from the C# compiler, a newer C# pattern on line 5,198 stopped Tree-sitter from reporting any function after that point. GitGalaxy found 316 functions in the rest of the file.

When two tools disagree, we read the source to see which one is wrong. As of 24 December 2026, 210 of the 278 kinds of disagreement had been settled, and 68 were still open.
