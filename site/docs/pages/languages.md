---
title: Languages supported
description: The languages GitGalaxy reads, and what it captures from each one.
---
!language-counts

## Look something up

Choose a language, a family, or one of each. A language shows everything captured from it. A family shows which languages have it.

!explorer

## Languages and their structure

A check means the scan records it. N/A means the language does not have it. The column headings lead to the detailed pages on GitHub, and [How accurate it is](page:results-by-language) gives the measured figures.

!language-table

!counted-only

## How complete it is

!gap-counts

**Not built yet** means the language has something a [keyword family](page:keyword-families) should count, and GitGalaxy has no rule for it. Most of these are in the newer families for AI libraries, cryptography, deferred work, matrix math and security review, which were written for Python, JavaScript and TypeScript first. Windows batch, GLSL, HLO and MLIR account for many of the rest: so far they have only one or two rules each.

!known-gaps

**Not yet assessed** means there is no rule, and we have not settled whether there should be one.

## What the scores mean

A **measured** rule has been tested on code where the right answer was known. The score is the lower of two figures: how many real cases the rule found, and how many of its matches were right. Some tests are small, so treat scores as a guide.

A rule marked **built, not tested** is in use, but no test has given it a score. About half of these have had a narrower check, which only tests whether the rule ignores the same words in comments and strings.
