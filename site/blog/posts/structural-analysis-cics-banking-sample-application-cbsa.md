---
title: "Structural Analysis of cics-banking-sample-application-cbsa"
date: 2026-12-16
description: "IBM's CICS banking sample deletes a customer and reports success even when deleting their accounts failed, leaving orphan accounts in Db2. The same code is in its successor, Bank-of-Z; filed as IBM/Bank-of-Z#381."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 1
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-banking-sample-application-cbsa/tree/417334533178ab6e753cc64b0e0e5cf0b4952704"><code>cicsdev/cics-banking-sample-application-cbsa</code></a> at <code>4173345</code> (archived 2026). Re-checked in its successor <a href="https://github.com/IBM/Bank-of-Z/tree/d61b8b9954413cf313bb565aee8c63848496c4e9"><code>IBM/Bank-of-Z</code></a> at <code>d61b8b9</code>. Upstream issue: <a href="https://github.com/IBM/Bank-of-Z/issues/381"><code>IBM/Bank-of-Z#381</code></a>.
</div>

## What we scanned

We scanned the CBSA repository at commit 4173345 with GitGalaxy and re-checked every finding in its successor, Bank-of-Z. The scan split CBSA into 258 units (COBOL paragraphs, plus Java and shell functions) and the passes flagged 200 of them. We read 27 leads from the top of the ranking and from the two programs the source counts singled out. Three were confirmed, and they come down to two problems. The method is on the [series page](/blog/cics-structural-analysis/).

## What it does

CBSA, the CICS Bank Sample Application, simulates a bank as a teller sees it: add a customer, open accounts, pay money in and out, transfer, delete. IBM put it on GitHub in 2022 as a teaching aid and a test bed for CICS tools. In 2026 IBM archived it and pointed users to [IBM/Bank-of-Z](https://github.com/IBM/Bank-of-Z), which carries the same CICS programs under the same names.

## Architecture

CBSA has 31 COBOL programs in three layers.

- **Screens.** A menu program, BNKMENU, and eight BNK1 screen programs, one per task. Each sends a 3270 screen and LINKs to one back-end program.
- **Back end.** Eleven programs own the data. CRECUST, INQCUST, UPDCUST and DELCUS handle customers. CREACC, INQACC, INQACCCU, UPDACC and DELACC handle accounts. DBCRFUN pays money in and out, and XFRFUN transfers it.
- **Support.** CRECUST starts five credit-agency stubs (CRDTAGY1 to 5) in parallel with the CICS asynchronous API. BANKDATA is a batch job that loads test data, ABNDPROC logs abends, and a few small programs hand out counters.

Customers live in a VSAM file. Accounts, the transaction log (PROCTRAN) and the counters (CONTROL) are Db2 tables. Bank-of-Z moves customers into Db2 as well. Java front ends call the same back-end programs.

The back-end programs report failure by setting a success flag in the COMMAREA and returning normally. They don't abend. That convention is where the main defect sits.

## What could be improved, and why

### Deleting a customer can leave their accounts behind

<figure>
<svg viewBox="0 0 690 305" width="100%" role="img" aria-label="DELCUS calls INQACCCU, then DELACC for each account, then deletes the customer, and reports success to the screen without reading either program's success flag. CREACC reads the same INQACCCU flag." font-family="system-ui,sans-serif"><defs><marker id="ARR" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#b7c1ca"/></marker><marker id="ARRM" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#ffb020"/></marker><marker id="ARRA" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#00f3ff"/></marker></defs><rect x="20" y="125" width="120" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="80.0" y="145" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">BNK1DCS</text><text x="80.0" y="162" text-anchor="middle" fill="#8a97a3" font-size="12">delete screen</text><rect x="205" y="125" width="120" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="265.0" y="145" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">DELCUS</text><text x="265.0" y="162" text-anchor="middle" fill="#8a97a3" font-size="12">customer delete</text><rect x="410" y="30" width="140" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="480.0" y="50" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">INQACCCU</text><text x="480.0" y="67" text-anchor="middle" fill="#8a97a3" font-size="12">1. list accounts</text><rect x="410" y="127" width="140" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="480.0" y="147" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">DELACC</text><text x="480.0" y="164" text-anchor="middle" fill="#8a97a3" font-size="12">2. delete each</text><rect x="410" y="224" width="140" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="480.0" y="244" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">DELETE</text><text x="480.0" y="261" text-anchor="middle" fill="#8a97a3" font-size="12">3. customer row</text><rect x="580" y="30" width="90" height="50" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="625.0" y="50" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">CREACC</text><text x="625.0" y="67" text-anchor="middle" fill="#8a97a3" font-size="12">account add</text><line x1="325" y1="138" x2="408" y2="62" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#ARR)"/><line x1="325" y1="150" x2="408" y2="152" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#ARR)"/><line x1="325" y1="162" x2="408" y2="246" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#ARR)"/><line x1="205" y1="150" x2="142" y2="150" stroke="#ffb020" stroke-width="1.4" marker-end="url(#ARRM)"/><text x="173" y="140" text-anchor="middle" fill="#ffb020" font-size="12">success</text><line x1="580" y1="55" x2="552" y2="55" stroke="#00f3ff" stroke-width="1.4" marker-end="url(#ARRA)"/><text x="352" y="84" text-anchor="end" fill="#ffb020" font-size="12">flag never read</text><text x="386" y="141" text-anchor="middle" fill="#ffb020" font-size="12">flag never read</text><text x="625" y="98" text-anchor="middle" fill="#00f3ff" font-size="12">checks the</text><text x="625" y="113" text-anchor="middle" fill="#00f3ff" font-size="12">same flag</text><text x="20" y="290" text-anchor="start" fill="#8a97a3" font-size="12">INQACCCU and DELACC report failure in the COMMAREA and return normally. DELCUS carries on.</text></svg>
<figcaption>How DELCUS deletes a customer. The two flags in amber are the ones it never reads; CREACC reads the first of them.</figcaption>
</figure>

DELCUS deletes a customer in three steps ([Bank-of-Z DELCUS.cbl](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELCUS.cbl#L320-L347)). It LINKs to INQACCCU to list the customer's accounts, LINKs to DELACC once per account, then deletes the customer and reports success. It never reads the success flag from INQACCCU or from DELACC. This is the account loop in Bank-of-Z ([lines 378-390](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELCUS.cbl#L378-L390)):

```cobol
                   EXEC CICS LINK PROGRAM('DELACC  ')
                        COMMAREA(DELACC-COMMAREA)
                        END-EXEC

                   DISPLAY 'DELCUS: DELACC returned, success='
                           DELACC-COMM-DEL-SUCCESS

           END-PERFORM.

           DISPLAY 'DELCUS: All accounts deleted'.
```

Bank-of-Z added the DISPLAY lines, so a failure now shows in the log. The program still goes on to delete the customer.

Two paths lead to orphan accounts. If INQACCCU fails, for example on a Db2 timeout, it rolls back and returns "failed, no accounts". DELCUS skips the account step, deletes the customer and tells the teller that the customer and their accounts are gone. Every account row is still in Db2. If a DELACC delete fails ([DELACC.cbl lines 438-448](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELACC.cbl#L438-L448)), the same happens for that account. On a deadlock (SQLCODE -911) the CICS Db2 attachment rolls back the whole unit of work, including the account deletes that had already worked. DELCUS then deletes the customer and commits, and every account is left behind.

CREACC makes the same INQACCCU call and does check the flag ([CREACC.cbl lines 371-373](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L371-L373)). That sibling is the clearest evidence that the check was meant to be there.

The fix is to stop when either flag says 'N', roll back or abend before the customer is deleted, and return "failed" to the screen. The same logic is in the original CBSA [DELCUS.cbl](https://github.com/cicsdev/cics-banking-sample-application-cbsa/blob/417334533178ab6e753cc64b0e0e5cf0b4952704/src/base/cobol_src/DELCUS.cbl#L247-L337), without the DISPLAY lines. Filed as [IBM/Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381).

### A failed account create still bumps the counters

CREACC adds 1 to the account number and the account count in the CONTROL table ([line 594](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L594) and [line 778](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L778)) before it inserts the account. If the insert fails ([lines 949-956](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L949-L956)), CREACC returns failure code 7 without a rollback, and the counter changes are committed. The count is now one too high. Nothing in the estate reads it, so the harm is small. CRECUST does it in the safe order, counting a customer only after the insert works. We mentioned it in the same issue.

### What we read and left alone

The ENQ locks in CREACC and CRECUST are released, or the task abends, on every error path. XFRFUN rolls back or abends if the second half of a transfer fails. A failed audit-row insert always abends, which backs out the customer file change too. DBCRFUN and XFRFUN read a balance and write back a new one under uncommitted read, so two tasks posting to one account at the same moment might overwrite each other. That needs a timing test to settle, and we didn't count it.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate. Leads read against the source by Claude agents; the first finding read a second time before filing, the second once. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
