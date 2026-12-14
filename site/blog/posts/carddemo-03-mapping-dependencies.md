---
title: "03. Mapping Mainframe Dependencies by Example: Calls, Copybooks, JCL, Orphans, and Dynamic Dispatch"
date: 2026-12-14
description: "Concrete CardDemo examples of program-to-program calls, shared copybooks, JCL-to-dataset-to-program wiring, indirect data coupling, orphaned paragraphs, and dynamic dispatch."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 3
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. Every file path, line number, and query result comes from <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>) and a full-precision GitGalaxy scan.
</div>

In a modern TypeScript or Java codebase, finding dependencies mostly means reading `import` statements and method calls.

On a mainframe, `CALL` is only one of half a dozen ways two pieces of code depend on each other. Programs hand control across CICS transactions via `XCTL`, submit batch jobs through an internal reader, share fixed-byte layouts through copybooks, and pass state silently through VSAM datasets and Db2 tables without ever naming each other in code.

Using concrete examples straight from AWS CardDemo, here is how you untangle all six layers of mainframe dependencies—and where static analysis hits real edge cases like orphaned paragraphs and dynamic dispatch.

## 1. Program-to-Program Relationships (Five Different Mechanisms)

Even inside a 44-program sample app, CardDemo uses **five distinct mechanisms** for one program to invoke another:

| Mechanism | Concrete CardDemo Example | What Happens at Runtime |
|---|---|---|
| **Static COBOL `CALL`** | [`CBSTM03A.CBL#L351`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBSTM03A.CBL#L351) → `CALL 'CBSTM03B' USING WS-M03B-AREA` | Direct subroutine call inside the same batch step (also `COACTUPC` → `CALL 'CSUTLDTC'`, `CBACT01C` → `CALL 'COBDATFT'`, `COBSWAIT` → `CALL 'MVSWAIT'`) |
| **CICS `LINK`** | [`COPAUS1C.cbl#L248-L250`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq/cbl/COPAUS1C.cbl#L248-L250) → `EXEC CICS LINK PROGRAM(WS-PGM-AUTH-FRAUD)` | Calls `COPAUS2C` (Db2 fraud insert) and **returns** to `COPAUS1C` |
| **CICS `XCTL`** | [`COCRDLIC.cbl#L402-L404`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl#L402-L404) → `EXEC CICS XCTL PROGRAM(LIT-MENUPGM)` | Transfers control to `COMEN01C` **without returning** |
| **CICS `RETURN TRANSID`** | Every interactive screen (`COSGN00C`, `COACTUPC`, ...) | Ends the task and names the next CICS transaction ID wired in [`CARDDEMO.CSD`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/csd/CARDDEMO.CSD) |
| **Online-to-Batch `INTRDR`** | [`CORPT00C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CORPT00C.cbl) → writes `TRNRPT00` (`EXEC TRANREPT`) to the Internal Reader | An online 3270 screen submits a batch JCL job (`CBTRN03C`) asynchronously |

## 2. Shared Copybooks (Compile-Time & Layout Coupling)

In COBOL, `COPY` statements inline shared record layouts at compile time, making copybooks the highest blast-radius files in the repository:

- **[`app/cpy/COCOM01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COCOM01Y.cpy)** (`CARDDEMO-COMMAREA`) has **21 inbound importers**—every interactive CICS screen depends on its exact byte layout to pass session state across `XCTL` and `RETURN`.
- **[`app/cpy/CVACT01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/CVACT01Y.cpy)** (the 300-byte `ACCOUNT-RECORD`) has **14 inbound importers spanning all four subsystems**: Core Online (`COACTVWC`, `COACTUPC`, `COBIL00C`, `COTRN02C`), Core Batch (`CBACT01C`, `CBACT04C`, `CBTRN01C`, `CBTRN02C`, `CBSTM03A`, `CBEXPORT`, `CBIMPORT`), IMS/Db2/MQ (`COPAUA0C`, `COPAUS0C`), and VSAM/MQ (`COACCT01`).

None of those 14 programs `CALL` each other—yet resizing one field in `CVACT01Y.cpy` touches all 14.

## 3. JCL Jobs → Datasets → Programs (The Three-Hop Wiring)

A COBOL batch program never hardcodes a physical filename. Wiring a batch job to its data takes **three hops** across COBOL and JCL.

Take **[`app/jcl/POSTTRAN.jcl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/jcl/POSTTRAN.jcl)**:

1. **JCL Step → Program:** Line 23 runs `STEP15 EXEC PGM=CBTRN02C`.
2. **JCL DD → Physical z/OS Dataset (`DSN`):** Lines 28–41 bind six logical DD names to physical datasets:
   - `TRANFILE` → `AWS.M2.CARDDEMO.TRANSACT.VSAM.KSDS` (`DISP=SHR`)
   - `DALYTRAN` → `AWS.M2.CARDDEMO.DALYTRAN.PS` (`DISP=SHR`)
   - `XREFFILE` → `AWS.M2.CARDDEMO.CARDXREF.VSAM.KSDS` (`DISP=SHR`)
   - `DALYREJS` → `AWS.M2.CARDDEMO.DALYREJS` (`DISP=NEW`)
   - `ACCTFILE` → `AWS.M2.CARDDEMO.ACCTDATA.VSAM.KSDS` (`DISP=SHR`)
   - `TCATBALF` → `AWS.M2.CARDDEMO.TCATBALF.VSAM.KSDS` (`DISP=SHR`)
3. **COBOL `SELECT ... ASSIGN TO` → DD Name:** Inside [`CBTRN02C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl), `SELECT ACCOUNT-FILE ASSIGN TO ACCTFILE` links the internal COBOL handle to the JCL DD, and `OPEN I-O` confirms it both reads and mutates `ACCTDATA.VSAM.KSDS`.

Online CICS programs follow a parallel three-hop chain: `EXEC CICS READ DATASET('CXACAIX')` in [`COACTUPC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl) → `DEFINE FILE(CXACAIX)` in [`CARDDEMO.CSD`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/csd/CARDDEMO.CSD) → `IDCAMS DEFINE PATH` / `DEFINE AIX (KEYS(11 25))` in [`XREFFILE.jcl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/jcl/XREFFILE.jcl).

## 4. Direct vs. Indirect Dependencies

```text
  Direct Control (XCTL)             Indirect Data Coupling (Zero CALL/XCTL)
  ─────────────────────             ───────────────────────────────────────
  COSGN00C ─► COMEN01C ─► COBIL00C ──(REWRITE)──► ACCTDATA.VSAM.KSDS ─ ─► POSTTRAN (CBTRN02C)
                                   ──(WRITE)────► TRANSACT.VSAM.KSDS ─ ─► INTCALC  (CBACT04C)
                                                                     ─ ─► TRANREPT (CBTRN03C)
                                                                     ─ ─► CREASTMT (CBSTM03A)

  Cross-Database Bridge (Db2 → VSAM):
  COTRTUPC ─(SQL UPDATE)─► Db2 TRANSACTION_TYPE ─(TRANEXTR/DSNTIAUL)─► TRANTYPE VSAM ─► CBTRN03C
```

- **Direct dependency:** `COSGN00C` → `COMEN01C` → `COBIL00C`. Visible immediately from `XCTL`.
- **Indirect data dependency:** `COBIL00C` (online Bill Payment) zeroes an account's balance in `ACCTDAT` and writes a payment record to `TRANSACT`. Hours later, `CBTRN02C`, `CBACT04C`, `CBTRN03C`, and `CBSTM03A` all consume those exact records with zero direct call edges between them.
- **Indirect cross-database dependency:** `COTRTUPC` updates Db2 `TRANSACTION_TYPE`; nightly `TRANEXTR` dumps it to `TRANTYPE` VSAM, which `CBTRN03C` reads.

## 5. Orphaned Code (And the Entry-Point Trap)

Querying GitGalaxy's `function_data` call graph on CardDemo immediately surfaces concrete orphaned paragraphs with **zero `PERFORM` or `GO TO` callers** anywhere in their file:

- **[`COCRDLIC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl):** `SEND-PLAIN-TEXT` ([line 1422](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl#L1422)) and `SEND-LONG-TEXT` ([line 1441](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl#L1441))—never invoked.
- **[`COCRDSLC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDSLC.cbl):** `9150-GETCARD-BYACCT` ([line 779](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDSLC.cbl#L779)) and `SEND-LONG-TEXT` ([line 820](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDSLC.cbl#L820))—leftover lookup and display routines with zero callers.
- **[`COACTUPC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl):** `1230-EDIT-ALPHANUM-REQD` ([line 1955](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl#L1955)) and `1240-EDIT-ALPHANUM-OPT` ([line 2061](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl#L2061))—unreferenced validation paragraphs.

**The entry-point trap:** A naive "zero inbound callers" query also flags `0000-MAIN` in every program, and at the program level flags top-level CICS transactions or batch jobs unless you cross-reference `CARDDEMO.CSD` (`DEFINE TRANSACTION`) and JCL (`EXEC PGM=`). Good orphan detection always subtracts declared entry points—and checks dynamic callers—before calling anything dead.

## 6. Dynamic Calls (Where Literals Disappear)

CardDemo includes three real-world flavors of dynamic dispatch:

1. **Constant-backed dynamic `CALL`:** [`CSDB2RPY.cpy#L57`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cpy/CSDB2RPY.cpy#L57) executes `CALL LIT-DSNTIAC USING DFHEIBLK`—syntactically a dynamic `CALL` via identifier, even though `LIT-DSNTIAC` is a `WORKING-STORAGE` constant (`VALUE 'DSNTIAC'`).
2. **Table-driven CICS `XCTL`:** [`COMEN01C.cbl#L156-L158`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COMEN01C.cbl#L156-L158) executes `EXEC CICS XCTL PROGRAM(CDEMO-MENU-OPT-PGMNAME(WS-OPTION))`. Resolving it statically requires reading the 11-entry `VALUE` table in [`COMEN02Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COMEN02Y.cpy) to enumerate all 11 candidate targets.
3. **Caller-supplied `COMMAREA` return `XCTL`:** [`COCRDUPC.cbl#L473-L475`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDUPC.cbl#L473-L475) and [`COTRTLIC.cbl#L620-L622`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cbl/COTRTLIC.cbl#L620-L622) execute `EXEC CICS XCTL PROGRAM(CDEMO-TO-PROGRAM)`—populated inside `CARDDEMO-COMMAREA` by whichever screen navigated there, requiring inter-procedural tracking across callers.

Combining all six layers into one queryable graph turns 44 seemingly disconnected COBOL files into a complete impact map.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-02-day1-assessment/">&larr; 02. Day 1 on a Mainframe Estate</a></div>
  <div><span>Next</span><a href="/blog/carddemo-04-quirks-and-bugs/">04. 12 Quirks and Edge-Case Bugs in CardDemo &rarr;</a></div>
</nav>
