---
title: How one function is read
description: Watch the scanner read a real function from the zlib library, one keyword family at a time.
---
!film[function-c](GitGalaxy reads gzeof(), a function from zlib that reports whether a compressed file has been read to its end. Code © Jean-loup Gailly and Mark Adler, zlib license.)

The scan takes five steps:

1. **Recognize the language.** Here it is C.
2. **Find the function.** It records the name, where the function starts, and its one parameter.
3. **Count the keyword families.** Each color is one family.
4. **Measure size and comments.** This one has 13 lines and three comments.
5. **Record the fingerprint.** For each family, it notes whether the function uses it.

## What the counts say

| Family | Count | What was found |
|---|---|---|
| Branches | 3 | Two `if` and one `?` |
| Short-circuit logic | 1 | One `&&` |
| Pointers | 4 | Four uses of `->` |
| State changes | 1 | `state =` |
| Public surface | 1 | Other files can call this function |

You can already describe it: a short function that makes a few decisions, looks at existing data, and changes almost nothing.

The film was made with an earlier version, which counted `&&` as a fourth branch.

## What is ignored

The scanner does not interpret names. A function called `safeDelete` gets no credit for the word "safe". Comments are read separately from code, so a keyword in a comment is not counted as code.

## The same steps in other languages

The [Python](/docs/media/function-python.mp4), [Java](/docs/media/function-java.mp4) and [COBOL](/docs/media/function-cobol.mp4) films show the same process.
