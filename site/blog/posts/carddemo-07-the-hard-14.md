---
title: "07. The Hard 14: Assembler, Control Blocks, IMS, and MQ"
date: 2026-12-14
description: "A line-by-line look at the 14 CardDemo programs that stayed at L0: 6 IMS DB programs, 3 MQ services missing vendor copybooks, 3 z/OS control-block and Assembler programs, and 2 single-hole near-misses."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 7
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. Every hole count, refusal reason, and file link comes from GitGalaxy's evidence report on <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>).
</div>

In Post 5, we saw that **30 of CardDemo's 44 COBOL programs** translate whole with zero holes—and **26** already run equivalent against our GnuCOBOL + CICS + Db2 oracle.

In any honest mainframe modernization report, the most valuable page is not the 30 programs that sailed through. It is the **14 programs that stayed at L0**. Because our deterministic translator refuses to guess, every blocker across those 14 programs is named explicitly—**3 whole-program refusals** and **68 individual `Hole`s**.

## The 14 L0 Programs by Blocker Category

| Category | Programs | Exact Blockers Reported |
|---|---:|---|
| **1. IMS DB (`EXEC DLI` / `CBLTDLI`)** | 6 | `CBPAUP0C` (11 holes), `COPAUS0C` (14), `COPAUS1C` (15), `DBUNLDGS` (5), `PAUDBLOD` (4), `PAUDBUNL` (3) |
| **2. IBM MQ & Missing Vendor Copybooks** | 3 | `COPAUA0C` (`CMQODV`), `COACCT01` (`CMQGMOV`), `CODATE01` (`CMQGMOV`) — refused whole |
| **3. z/OS Control Blocks, `ALTER` & Assembler** | 3 | `CBSTM03A` (9 holes), `CBSTM03B` (3), `COBSWAIT` (2) |
| **4. One-Hole Near-Misses** | 2 | `COTRTLIC` (1 hole: dynamic `CALL`), `COPAUS2C` (1 hole: `ASKTIME NOHANDLE`) |

## 1. IMS DB: Hierarchical Databases Don't Map One-to-One (6 Programs)

Six L0 programs live in [`app/app-authorization-ims-db2-mq/`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq) and talk to **IMS DB**: `CBPAUP0C`, `COPAUS0C`, and `COPAUS1C` via `EXEC DLI` / `DIBSTAT`, and `DBUNLDGS`, `PAUDBLOD`, and `PAUDBUNL` via `ENTRY 'DLITCBL'` + `CALL 'CBLTDLI'`. Most of their COBOL still translates cleanly (`COPAUS0C` translates 356 of 370 statements), leaving only the IMS boundaries explicitly marked for an architectural decision (hierarchical segments to relational or document storage).

## 2. IBM MQ & Missing Vendor Copybooks (3 Programs Refused Whole)

[`COPAUA0C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq/cbl/COPAUA0C.cbl) (`missing copybook CMQODV`), [`COACCT01.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-vsam-mq/cbl/COACCT01.cbl) (`missing copybook CMQGMOV`), and [`CODATE01.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-vsam-mq/cbl/CODATE01.cbl) (`missing copybook CMQGMOV`) depend on IBM MQ product copybooks from mainframe `SYSLIB` libraries that are not in the repository. Without the exact copybook bytes, refusing by name is the only honest answer.

## 3. z/OS Control Blocks, `ALTER`, and Assembler (3 Programs)

- **[`CBSTM03A.CBL`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBSTM03A.CBL) (415/424 statements, 9 holes):** Uses `SET ADDRESS OF` pointer chains to walk z/OS control blocks (`PSA` → `TCB` → `TIOT`) and uses legacy `ALTER` (self-modifying `GO TO` targets).
- **[`CBSTM03B.CBL`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBSTM03B.CBL) (50/53 statements, 3 holes):** I/O subprogram for `CBSTM03A` on `TRNX-FILE`.
- **[`COBSWAIT.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBSWAIT.cbl) (2/4 statements, 2 holes):** Reads `SYSIN` and calls [`app/asm/MVSWAIT.asm`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/asm/MVSWAIT.asm), an HLASM timer routine.

## 4. Two "One-Hole" Near-Misses (Why L0 Is Strict)

- **[`COTRTLIC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cbl/COTRTLIC.cbl) (631/632 statements, 1 hole):** Passes **27 of 27 live Db2 scenarios**, held at L0 by one dynamic `CALL` to `DSNTIAC`.
- **[`COPAUS2C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq/cbl/COPAUS2C.cbl) (55/56 statements, 1 hole):** Passes **5 of 5 scenarios** at 100% paragraph and branch coverage, held at L0 by one `EXEC CICS ASKTIME NOHANDLE` hole.

Keeping both at L0 is intentional: **L1 means zero holes, no exceptions.** That is what a real modernization plan looks like: not a promise that everything converts magically, but a clear map separating what can be **translated and proven automatically** from the exact handful of architectural boundaries that deserve human engineering.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-06-proving-equivalence/">&larr; 06. Proving Equivalence Without a Mainframe</a></div>
  <div><span>Next</span><a href="/blog/carddemo-08-architectural-comparisons/">08. Architectural Comparisons: 4 Novel Gaps in CardDemo &rarr;</a></div>
</nav>
