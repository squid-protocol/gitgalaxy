---
title: "Taking Apart AWS CardDemo: start here"
date: 2026-12-16
description: "A guide to the eight-part CardDemo series: what is in AWS's mainframe sample, how GitGalaxy maps it without a compiler, how it was translated to Java and proved equivalent, and what the comparisons turned up."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 0
---

<div class="draft-banner">
<strong>Draft.</strong> Landing page for the CardDemo series. Every post points at <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> at commit <code>59cc6c2</code>.
</div>

[AWS CardDemo](https://github.com/aws-samples/aws-mainframe-modernization-carddemo) is a credit-card application written for the mainframe: COBOL programs, CICS screens, nightly JCL batch, VSAM files, plus optional IMS, Db2 and MQ modules. AWS publishes it so modernization tools have something realistic to practise on. We used it the same way, and this series is the record of what we did with it, in the order we did it.

## The series

| # | Post | What it covers |
|---|---|---|
| 1 | [CardDemo Teardown](/blog/carddemo-01-teardown/) | What is in the estate: 329 files in 9 languages, online versus batch, and what a 2.4-second scan recovers with no compiler. |
| 2 | [Day 1 on a Mainframe Estate](/blog/carddemo-02-day1-assessment/) | The six questions a modernization lead asks in week one, answered from one scan. |
| 3 | [Mapping Mainframe Dependencies](/blog/carddemo-03-mapping-dependencies/) | Calls, copybooks, JCL-to-dataset wiring, orphans and dynamic dispatch, with CardDemo examples. |
| 4 | [12 Quirks and Edge-Case Bugs](/blog/carddemo-04-quirks-and-bugs/) | The defects and odd behaviours a translator has to keep, found by running the code. |
| 5 | [Translating CardDemo to Java](/blog/carddemo-05-translating-to-java/) | Deterministic translation, then readability work under proof, and the L0 to L5 evidence ladder. |
| 6 | [Proving Equivalence Without a Mainframe](/blog/carddemo-06-proving-equivalence/) | GnuCOBOL and Db2 containers, a CICS stub, fault injection and mutation testing. |
| 7 | [The Hard 14](/blog/carddemo-07-the-hard-14/) | The programs still at L0: IMS, MQ, Assembler and control blocks. |
| 8 | [Architectural Comparisons](/blog/carddemo-08-architectural-comparisons/) | Comparing CardDemo's structure with 990,624 functions in five modern languages, and the 4 gaps it led to ([issue #156](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/156)). |

## How to read it

If you only want the estate and what a scan shows, read posts 1 to 3. If you are planning a COBOL-to-Java move, posts 4 to 7 are the translation and proof work. Post 8 is the comparison method that we then took to five more CICS samples: that work has its own series, [Structural Analysis of CICS Samples](/blog/cics-structural-analysis/).
