---
title: Comparing code by its shape
description: A function's fingerprint records which keyword families it uses, so similar code can be found even after it has been renamed.
---
A function's fingerprint is a row of yes-or-no answers, one for each keyword family. Does it make decisions? Yes. Does it read files? No. Two functions with the same answers have the same shape, whatever they are called.

## Most code uses common shapes

!film[lattice](Shapes grow one keyword family at a time. Each circle is a shape, and larger circles are shapes that more functions share.)

We compared 6.9 million functions from 571 repositories in 56 languages. Half of them fall into just 200 shapes. In total there are 314,979 different shapes, and most are rare.

So a common shape tells you little about where a function came from, while a rare one is a useful clue. This is early research, not a finished feature of the scanner.

## Finding a copy without its name

Copied code is usually renamed and edited, and a text search then misses it. Structure changes less.

!film[copyfinding](Each OpenSSL function on the left is compared with all 6,802 functions in BoringSSL. Purple lines join the copies that were ranked first.)

BoringSSL began as a copy of OpenSSL, so we know which functions should match. We ranked candidates by structure, never by the function's own name, across 572 known copies:

| What is compared | True copy ranked first |
|---|---|
| A summary of the function's structure | 11% |
| That, plus the functions it calls and the order of its control flow | 44% |

Ranking the right function first out of 6,802 candidates, without using the function's own name, is far better than chance. It still misses more than half. Treat a match as a lead to check, not as proof of copying.

## Why it matters

When a library is copied into another project, later security fixes to the original do not arrive by themselves. Finding the copy is the first step to finding the missing fix.
