---
title: Languages supported
description: The languages GitGalaxy reads, and what it captures from each one.
---
!language-counts

## Look something up

Choose a language, a family, or one of each. A language shows everything captured from it. A family shows which languages have it.

!explorer

## Languages and their structure

A check means the scan records it. N/A means the language does not have it. The column headings lead to the detailed pages on GitHub, and [How accurate it is](page:accuracy) gives the measured figures.

!language-table

!counted-only

## What is missing

Where a language has something a [keyword family](page:keyword-families) should count and GitGalaxy has no rule for it, we list it as known missing.

!gap-counts

Most of the known gaps are in the newer families for AI libraries, cryptography, deferred work, matrix math and security review. Those were written for Python, JavaScript and TypeScript first. Windows batch, GLSL, HLO and MLIR account for many of the rest: so far they have only one or two rules each.

!known-gaps

## What the scores mean

A **measured** rule has been tested on code where the right answer was known. The score is the lower of two figures: how many real cases the rule found, and how many of its matches were right. Some tests are small, so treat scores as a guide.

A rule marked **not measured** is in use, but we cannot yet say how well it works.
