---
title: "08. Architectural Comparisons: 4 Novel Gaps in CardDemo Without Compiling COBOL"
date: 2026-12-15
description: "Projecting AWS CardDemo into a Universal Basal Configuration against 990,624 functions across five modern languages surfaced 4 undocumented IMS, Db2, and MQ defects in 18 seconds."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 8
---

<div class="draft-banner">
<strong>Draft.</strong> Post 8 of the CardDemo Modernization Series. Every file link and line number below points to <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> at live <code>HEAD</code> commit <code>59cc6c2</code>. Upstream tracking issue: <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/156"><code>aws-samples/aws-mainframe-modernization-carddemo#156</code></a>.
</div>

In <a href="/blog/carddemo-04-quirks-and-bugs/">Post 4</a>, we documented 12 quirks and edge-case bugs in AWS CardDemo. Finding those 12 took a heavy runtime stack: translating the COBOL to Java, compiling under GnuCOBOL, wiring up a CICS stub and a real Db2 instance, injecting CICS/VSAM faults, and running mutation testing. Every single one of those 12 findings lived in the base VSAM/CICS module (`app/cbl/`).

Today we tried the opposite experiment: **zero build, zero compiler, zero IMS/MQ/Db2 runtime, and zero COBOL in our reference database.**

Instead, we projected CardDemo's **417 rich paragraphs and JCL/BMS units** (`236` `EXEC CICS` online paragraphs + `181` batch/other units) into a language-agnostic **Universal Basal Configuration (UBC)** and compared them against **990,624 battle-tested functions** from 927 open-source repositories across five modern languages (`C/C++`, `Python`, `Go`, `Rust`, and `JavaScript/TypeScript`).

The scan and all-language structural alignment took **18 seconds** — and surfaced **4 completely new, zero-overlap defects** in CardDemo's hardest-to-run **IMS + Db2 + MQ** extension modules (`app-authorization-ims-db2-mq/` and `app-transaction-type-db2/`).

## How Cross-Language Architectural Comparison Works

Standalone complexity metrics cannot tell you whether a function is missing a safety check. A pure math routine with `def_safety = 0` is healthy; a database-writing transaction handler with `def_safety = 0` is a landmine.

Comparative structural homology ("BLAST for Code") solves this by using the **ecosystem itself as the baseline**:

1. **Universal Basal Configuration (UBC):** Every function in GitGalaxy carries a 61-signal structural vector. To compare across languages without syntax noise (e.g., C pointers or Python comprehensions), we project onto the **35 Rosetta Universal Semantic Signals** calibrated with `keyword-rosetta` fidelity coefficients.
2. **Basal Standardization:** Each modern language (`C/C++`, `Python`, `Go`, `Rust`, `JS/TS`) is standardized to a shared neutral origin, while the target estate (COBOL/CICS) is projected against the **grand basal reference** so estate-wide systemic deficiencies are preserved rather than normalized away.
3. **Multi-Language Consensus Flagging:** We only flag a CardDemo paragraph when **at least 2 different modern languages unanimously agree** that structurally equivalent functions carry a defensive capability (`def_safety`, `def_cleanup`, `def_sync_locks`, `state_bailout_hits`) that the CardDemo paragraph lacks (`0` in CardDemo, `> 0` in the closest twins).

Across CardDemo's **236 `EXEC CICS` online paragraphs**, 23 were flagged by multi-language consensus on `def_safety` (`166/236` had `def_safety == 0`, and `230/236` had `def_cleanup == 0`). Opening the top four consensus-flagged paragraphs on disk immediately revealed four concrete, undocumented gaps.

## The 4 Novel Gaps Surfaced in 18 Seconds

| # | Program & Paragraph | Extension Module | Languages Flagging It | Verified Gap |
|---|---|---|---|---|
| **1** | `COPAUS1C.cbl` — `READ-AUTH-RECORD` | IMS + CICS | `python, go, js_ts, rust` (`def_safety`) | Error-path fall-through into `EXEC DLI GNP` on failed PCB + no `EXEC DLI TERM` cleanup |
| **2** | `COTRTUPC.cbl` — `9100-GET-TRANSACTION-TYPE` | Db2 + CICS | `python, go, js_ts, rust` (`def_safety`) | Missing `WHEN OTHER` on `SQLCODE` + raw `SQLERRM` leaked to terminal screen |
| **3** | `COPAUA0C.cbl` — `8400-UPDATE-SUMMARY` | IMS + MQ + CICS | `go, rust` (`def_safety`) | Unchecked financial `ADD` overflow (`ON SIZE ERROR` missing) + no `SYNCPOINT ROLLBACK` |
| **4** | `COBTUPDT.cbl` — `10031-INSERT-DB` | Db2 Batch | **All 5** (`js_ts, rust` safety; `c_cpp, python, go` cleanup) | Missing `WHEN OTHER` & `-803` duplicate-key guard + `ABEND` without `EXEC SQL ROLLBACK` |

### 1. Error-path fall-through into an unpositioned IMS DLI call (`COPAUS1C.cbl`)

In Pending Authorization Details ([`app/app-authorization-ims-db2-mq/cbl/COPAUS1C.cbl#L431-L491`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq/cbl/COPAUS1C.cbl#L431-L491)), `READ-AUTH-RECORD` schedules a PSB and runs `EXEC DLI GU` to position on the summary segment:

```cobol
           EVALUATE TRUE
               WHEN STATUS-OK
                  SET AUTHS-NOT-EOF              TO TRUE
               WHEN SEGMENT-NOT-FOUND
               WHEN END-OF-DB
                  SET AUTHS-EOF                  TO TRUE
               WHEN OTHER
                  MOVE 'Y'     TO WS-ERR-FLG
                  STRING
                  ' System error while reading Auth Summary: Code:'
                  IMS-RETURN-CODE
                  DELIMITED BY SIZE
                  INTO WS-MESSAGE
                  END-STRING
                  PERFORM SEND-AUTHVIEW-SCREEN
           END-EVALUATE

           IF AUTHS-NOT-EOF
              EXEC DLI GNP USING PCB(PAUT-PCB-NUM)
```

In the `WHEN OTHER` error branch, the paragraph sets `WS-ERR-FLG = 'Y'` and sends the error screen — **but never sets `AUTHS-EOF` to true and never returns.** If `AUTHS-NOT-EOF` was true from a prior state, control falls straight through to line 464 and executes `EXEC DLI GNP` against a failed/unpositioned PCB. In addition, `PERFORM SCHEDULE-PSB` (line 433) has no matching error-path `EXEC DLI TERM` cleanup.

### 2. Missing `WHEN OTHER` on Db2 `SQLCODE` + raw `SQLERRM` leak (`COTRTUPC.cbl`)

In Transaction Type Update ([`app/app-transaction-type-db2/cbl/COTRTUPC.cbl#L1469-L1511`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cbl/COTRTUPC.cbl#L1469-L1511)), `9100-GET-TRANSACTION-TYPE` evaluates `SQLCODE` after `EXEC SQL SELECT`:

```cobol
           EVALUATE TRUE
               WHEN SQLCODE = ZERO
                  SET FOUND-TRANTYPE-IN-TABLE     TO TRUE
               WHEN SQLCODE = +100
                  SET INPUT-ERROR                 TO TRUE
                  ...
               WHEN SQLCODE < 0
                  SET INPUT-ERROR                 TO TRUE
                  ...
                  SQLERRM OF SQLCA
                  DELIMITED BY SIZE
                  INTO WS-RETURN-MSG
                  END-STRING
           END-EVALUATE
```

There is **no `WHEN OTHER` branch**. Any positive Db2 warning code other than `+100` (for example, `+304`, `+445`, or `+802` truncation/arithmetic warnings) silently falls through without setting either `FOUND-TRANTYPE-IN-TABLE` or `INPUT-ERROR`, leaving downstream logic in an undefined state. On negative `SQLCODE`, line 1504 also concatenates raw `SQLERRM OF SQLCA` directly into the CICS terminal message `WS-RETURN-MSG`.

### 3. Unchecked financial arithmetic overflow and missing rollback (`COPAUA0C.cbl`)

In the MQ/IMS Authorization Processor ([`app/app-authorization-ims-db2-mq/cbl/COPAUA0C.cbl#L798-L848`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-authorization-ims-db2-mq/cbl/COPAUA0C.cbl#L798-L848)), `8400-UPDATE-SUMMARY` updates running authorization counters and credit balances:

```cobol
           IF AUTH-RESP-APPROVED
              ADD 1                         TO PA-APPROVED-AUTH-CNT
              ADD WS-APPROVED-AMT           TO PA-APPROVED-AUTH-AMT

              ADD WS-APPROVED-AMT           TO PA-CREDIT-BALANCE
              MOVE 0                        TO PA-CASH-BALANCE
           ELSE
              ADD 1                         TO PA-DECLINED-AUTH-CNT
              ADD PA-TRANSACTION-AMT        TO PA-DECLINED-AUTH-AMT
           END-IF
```

None of these financial `ADD` statements carry an `ON SIZE ERROR` clause — in COBOL, fixed-width `PIC` overflow silently truncates high-order digits rather than raising an exception. Immediately below (lines 824–847), if `EXEC DLI REPL` or `EXEC DLI ISRT` returns a non-OK status, the paragraph logs the error (`9500-LOG-ERROR`) and returns without issuing `EXEC CICS SYNCPOINT ROLLBACK`, risking partial IMS/MQ/Db2 state on multi-resource updates.

### 4. Missing `ROLLBACK`, `WHEN OTHER`, and duplicate-key handling on Db2 `INSERT` (`COBTUPDT.cbl`)

In the Db2 Transaction Type Batch Updater ([`app/app-transaction-type-db2/cbl/COBTUPDT.cbl#L132-L164`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cbl/COBTUPDT.cbl#L132-L164)), `10031-INSERT-DB` was flagged by **all five modern languages** (`js_ts` and `rust` on `def_safety`; `c_cpp`, `python`, and `go` on `def_cleanup`):

```cobol
           EVALUATE TRUE
               WHEN SQLCODE = ZERO
                  DISPLAY 'RECORD INSERTED SUCCESSFULLY'
               WHEN SQLCODE < 0
                  STRING ... INTO WS-RETURN-MSG END-STRING
                  PERFORM 9999-ABEND
           END-EVALUATE
```

Like `COTRTUPC`, it has no `WHEN OTHER` branch for positive `SQLCODE` warnings, no explicit handling for `SQLCODE = -803` (duplicate key on `INSERT`), and jumps straight to `9999-ABEND` on any negative `SQLCODE` without an explicit `EXEC SQL ROLLBACK` or cleanup step.

## Why This Matters for Real CICS Estates

In real enterprise mainframes, the modules that are hardest to spin up in a local test harness — the ones bridging **CICS, IMS DL/I, MQ, and Db2** — are the exact modules that accumulate silent error-handling gaps.

Comparing a mainframe estate against a multi-language modern corpus in a **Universal Basal Configuration** gives modernization teams a zero-build, 20-second architectural x-ray on Day 1:

1. **Audit every `EVALUATE SQLCODE` / `DIBSTAT` / `RESP`** for missing `WHEN OTHER` and missing error-path bailouts.
2. **Audit every financial `ADD` / `SUBTRACT` / `COMPUTE`** for missing `ON SIZE ERROR` guards.
3. **Audit every multi-resource `EXEC DLI` / `EXEC SQL` write** for missing `EXEC CICS SYNCPOINT ROLLBACK` / `EXEC SQL ROLLBACK` / `EXEC DLI TERM` cleanup.
4. **Separate operational telemetry from user-facing BMS map messages** so internal `SQLERRM` diagnostics never leak onto CICS screens.

Just as in <a href="/blog/carddemo-04-quirks-and-bugs/">Post 4</a>, **preserve first, fix second**: prove behavioral equivalence during translation, then land these four hardening improvements as clean, explicit, reviewable changes.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-07-the-hard-14/">&larr; 07. The Hard 14: Assembler, Control Blocks, IMS, and MQ</a></div>
  <div><span>Series</span><a href="/blog/">Back to GitGalaxy Blog</a></div>
</nav>
