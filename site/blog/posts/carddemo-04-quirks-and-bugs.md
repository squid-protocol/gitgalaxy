---
title: "04. 12 Quirks and Edge-Case Bugs in AWS CardDemo (And Why a Translator Has to Preserve Them)"
date: 2026-12-14
description: "Twelve quirks and edge-case defects surfaced in CardDemo—grouped by COBOL semantics, record layout, application logic, and setup fixtures—and why migration has to preserve them first."
series: "Taking Apart AWS CardDemo"
series_order: 4
---

<div class="source-note">
Every file link and line number points to <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>).
</div>

AWS did the mainframe modernization community a real service by open-sourcing [CardDemo](https://github.com/aws-samples/aws-mainframe-modernization-carddemo) under Apache-2.0. It is one of the very few public repositories that looks like a genuine mainframe estate—CICS screens, VSAM files, JCL, Db2, IMS, MQ, and Assembler all wired together.

When we translated CardDemo to Java and built an equivalence harness to run the original COBOL side-by-side (under GnuCOBOL, a CICS stub, and a real Db2 instance), we didn't stop at happy-path runs. We injected CICS/VSAM faults, pushed branch coverage toward 100%, and ran mutation testing on the translated Java.

Along the way, that deep pass surfaced a dozen edge-case behaviors and small defects inside the sample application itself. None of this is a knock on CardDemo—in fact, real production mainframes are full of these exact patterns. What makes them interesting is **what kind** of issue each one is, and what happens when a migration tool encounters them.

## At a Glance: Four Kinds of Findings

| Kind | What It Means | Examples in CardDemo |
|---|---|---|
| **COBOL Semantics** | Classic COBOL language behavior (`NEXT SENTENCE`, table bounds, `PIC` sizing) | `CBTRN03C`, `COMEN01C`, `COCRDLIC` |
| **Data & Record Layout** | Local record definitions drifting from shared copybooks or unpopulated fields | `COCRDUPC`, `COACTUPC` |
| **Application & Error Logic** | Unhandled fault branches, loop-exit conditions, overwritten messages, duplicate `DISPLAY`s | `COACTUPC`, `COACTVWC`, `COCRDLIC`, `COUSR00C`, `CBCUS01C`, `CBACT03C`, `CBTRN01C` |
| **Setup & Sample Data** | Reference lookup tables and ASCII/EBCDIC fixtures out of sync with validation rules | `CSLKPCDY.cpy`, `acctdata.txt` vs. `ACCTDATA.PS` |

## 1. COBOL Semantics

### 1. `NEXT SENTENCE` exits the whole loop (`CBTRN03C.cbl`)
In [`app/cbl/CBTRN03C.cbl#L170-L178`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN03C.cbl#L170-L178), the main loop checks each transaction's date against the report window:

```cobol
           PERFORM UNTIL END-OF-FILE = 'Y'
             IF END-OF-FILE = 'N'
                PERFORM 1000-TRANFILE-GET-NEXT
                IF TRAN-PROC-TS (1:10) >= WS-START-DATE
                   AND TRAN-PROC-TS (1:10) <= WS-END-DATE
                   CONTINUE
                ELSE
                   NEXT SENTENCE
                END-IF
```

In COBOL, `NEXT SENTENCE` jumps to the statement after the next period (`.`)—which sits after `END-PERFORM.`. In normal batch runs, the upstream JCL `SORT INCLUDE` filters out-of-range dates first, so this stays hidden. If an out-of-range record reaches `CBTRN03C` directly, the loop terminates early without printing grand totals.

### 2. Out-of-range menu options still subscript the menu table (`COMEN01C.cbl`)
In [`app/cbl/COMEN01C.cbl#L127-L138`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COMEN01C.cbl#L127-L138), invalid option numbers (`0` or `> 11`) set `WS-ERR-FLG = 'Y'`, and then the next `IF` immediately indexes `CDEMO-MENU-OPT-USRTYPE(WS-OPTION)` without checking `IF NOT ERR-FLG-ON`. Under default `NOSSRANGE`, COBOL reads adjacent working storage rather than throwing an exception.

### 3. Page 10 is numbered 1 (`COCRDLIC.cbl`, `COTRTLIC.cbl`)
In [`app/cbl/COCRDLIC.cbl#L237`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl#L237), `WS-CA-SCREEN-NUM` is `PIC 9(1)`. PF8 from page 9 adds 1 and leaves `0`, and the forward read raises a `0` to `1` on its first row. So the tenth page says page 1, and PF7 there answers `NO PREVIOUS PAGES TO DISPLAY`. [`COTRTLIC.cbl#L403`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/app-transaction-type-db2/cbl/COTRTLIC.cbl#L403) declares the same one-digit counter. CardDemo's 50 sample cards stop at page 8; the proof adds 14 synthetic cards to reach page 10.

## 2. Data & Record Layout

### 4. Unpopulated CVV field on card update (`COCRDUPC.cbl`)
In [`app/cbl/COCRDUPC.cbl#L1461-L1466`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDUPC.cbl#L1461-L1466), `9200-WRITE-PROCESSING` moves `CCUP-NEW-CVV-CD` (declared at [line 306](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDUPC.cbl#L306) and never assigned) into `CARD-UPDATE-CVV-CD` (`PIC 9(3)`), writing spaces over the card's existing CVV on a confirmed update.

### 5. `ACCT-UPDATE-RECORD` omits `ACCT-ADDR-ZIP` (`COACTUPC.cbl`)
In [`app/cbl/COACTUPC.cbl#L418-L433`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl#L418-L433), the local `ACCT-UPDATE-RECORD` omits the 10-byte `ACCT-ADDR-ZIP` field present in [`CVACT01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/CVACT01Y.cpy), shifting `ACCT-UPDATE-GROUP-ID` into the `ACCT-ADDR-ZIP` bytes and blanking `ACCT-GROUP-ID`.

## 3. Application & Error-Handling Logic

### 6. Unhandled customer lock-failure status (`COACTUPC.cbl`)
If the customer `READ ... UPDATE` fails ([line 3939](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl#L3939)), `COULD-NOT-LOCK-CUST-FOR-UPDATE` has no `WHEN` branch in `2000-DECIDE-ACTION` ([lines 2606–2615](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl#L2606-L2615)), falling into `WHEN OTHER` and displaying `"Changes committed to database"` when nothing was rewritten.

### 7. Missing account still enters edit mode (`COACTUPC.cbl`)
When an account lookup returns `NOTFND`, `9000-READ-ACCT` does not set the 88-level message flag that the caller tests, so control continues on to read the customer and open the edit screen with zeroed balances.

### 8. Overwritten blank-input message (`COACTVWC.cbl`)
In [`app/cbl/COACTVWC.cbl#L122-L124`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTVWC.cbl#L122-L124), mutation testing showed `"Account number not provided"` is unconditionally overwritten in the same paragraph by `"No input received"`.

### 9. Browse-start and `ENDBR` edge cases (`COCRDLIC.cbl` & `COUSR00C.cbl`)
Filtered browse in [`COCRDLIC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COCRDLIC.cbl) starts from the current page's first card rather than the file start; and in both `COCRDLIC` and [`COUSR00C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COUSR00C.cbl), a `NOTFND`/error on `STARTBR` followed by an unguarded `ENDBR` abends with `INVREQ`.

### 10. Duplicate `DISPLAY` and extra EOF iteration (`CBCUS01C`, `CBACT03C`, `CBTRN01C`)
[`CBCUS01C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBCUS01C.cbl#L78-L96) and [`CBACT03C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT03C.cbl#L78-L96) each `DISPLAY` every record twice (lines 78 and 96); and [`CBTRN01C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN01C.cbl) runs one extra lookup iteration at EOF using the last transaction's card number.

## 4. Setup, Reference Data & Fixtures

### 11. State/ZIP table format vs. validation logic (`CSLKPCDY.cpy` & `COACTUPC.cbl`)
[`app/cpy/CSLKPCDY.cpy#L1296`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/CSLKPCDY.cpy#L1296) stores digits 2–3 for leading-zero states (`'VT50'`), while `COACTUPC` checks digits 1–2 (`'05'`), rejecting real New England ZIPs like `VT 05401`. In addition, the sample `custdata.txt` fixture uses synthetic state/ZIP pairs that do not match the table.

### 12. ASCII vs. EBCDIC sample fixture divergence (`acctdata.txt` vs. `ACCTDATA.PS`)
On Record 49, [`app/data/EBCDIC/AWS.M2.CARDDEMO.ACCTDATA.PS`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/data/EBCDIC/AWS.M2.CARDDEMO.ACCTDATA.PS) has `ACCT-ADDR-ZIP = "ZEROAPR   "`, whereas [`app/data/ASCII/acctdata.txt`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/data/ASCII/acctdata.txt) has `"A000000000"`.

## The Modernization Lesson: Preserve First, Fix Second

In a real migration, **separating translation from bug-fixing is essential**:

1. **First, prove behavioral equivalence.** Reproduce the original system—including its quirks, edge cases, and fault behavior—so cutover carries zero undocumented behavioral drift.
2. **Second, fix defects intentionally.** Once equivalence is proven, fixing `COCRDUPC`'s CVV mapping or adding `WHEN COULD-NOT-LOCK-CUST-FOR-UPDATE` becomes a small, reviewable, single-purpose PR with its own ticket and test—not an accidental side effect of translation.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-03-mapping-dependencies/">&larr; 03. Mapping Mainframe Dependencies</a></div>
  <div><span>Next</span><a href="/blog/carddemo-05-translating-to-java/">05. Translating CardDemo to Java &rarr;</a></div>
</nav>
