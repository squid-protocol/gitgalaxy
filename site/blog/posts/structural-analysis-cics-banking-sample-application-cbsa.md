---
title: "Structural Analysis of cics-banking-sample-application-cbsa"
date: 2026-12-16
description: "IBM's CICS banking sample deletes a customer and reports success even when deleting their accounts failed, leaving orphan accounts in Db2. Still present in its successor, Bank-of-Z; filed as IBM/Bank-of-Z#381."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 1
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-banking-sample-application-cbsa/tree/417334533178ab6e753cc64b0e0e5cf0b4952704"><code>cicsdev/cics-banking-sample-application-cbsa</code></a> at <code>4173345</code> (archived 2026). Re-checked in its successor <a href="https://github.com/IBM/Bank-of-Z/tree/d61b8b9954413cf313bb565aee8c63848496c4e9"><code>IBM/Bank-of-Z</code></a> at <code>d61b8b9</code>. Upstream issue: <a href="https://github.com/IBM/Bank-of-Z/issues/381"><code>IBM/Bank-of-Z#381</code></a>.
</div>

The CICS Bank Sample Application (CBSA) is IBM's demonstration bank: customers in VSAM (Db2 in Bank-of-Z), accounts and the transaction log in Db2, 3270 screens and a web front end. It has 31 COBOL programs, and many come in sibling sets: CREACC / DELACC / UPDACC / INQACC for accounts, CRECUST / DELCUS / UPDCUST / INQCUST for customers. That makes it a good fit for comparing siblings.

IBM archived the repository in 2026 and pointed to [Bank-of-Z](https://github.com/IBM/Bank-of-Z), which carries the same CICS programs under the same names. So every defect below was checked again in Bank-of-Z before anything was written.

## Process

The method is described in the [series landing page](/blog/cics-structural-analysis/). For CBSA:

- 258 paragraphs had enough structure to compare; 129 of them run under CICS.
- 200 were flagged by at least one pass: cross-language twins, masked twins, siblings, or the source counts.
- We read 27 leads, covering the top-ranked paragraphs and every program the source counts pointed at. Results: 3 confirmed, 2 by design, 2 handled elsewhere, 20 noise.

The source counts pointed at the right place. DELCUS stood out for doing two READ UPDATE calls with no REWRITE, and CREACC for six SQL statements with no rollback. The READ UPDATE turned out fine (DELETE always follows). The real problem in DELCUS was one step up, in what it does with the answers from the programs it calls.

## Finding 1: deleting a customer can leave their accounts behind

**Programs:** DELCUS, with INQACCCU and DELACC. **Filed:** [IBM/Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381).

DELCUS deletes a customer in three steps ([Bank-of-Z DELCUS.cbl](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELCUS.cbl#L320-L347)):

1. LINK to INQACCCU to list the customer's accounts.
2. LINK to DELACC once for each account.
3. Delete the customer and set the success flag.

Both INQACCCU and DELACC report failure by setting a flag in the COMMAREA and returning normally. Neither abends. DELCUS never looks at either flag. Here is the account loop in Bank-of-Z ([lines 378-390](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELCUS.cbl#L378-L390)):

```cobol
                   EXEC CICS LINK PROGRAM('DELACC  ')
                        COMMAREA(DELACC-COMMAREA)
                        END-EXEC

                   DISPLAY 'DELCUS: DELACC returned, success='
                           DELACC-COMM-DEL-SUCCESS

           END-PERFORM.

           DISPLAY 'DELCUS: All accounts deleted'.
```

Bank-of-Z added the DISPLAY lines, so the failure now shows up in the log. The program still carries on to delete the customer.

**What happens when it fails:**

- If INQACCCU fails (a Db2 timeout on its cursor, say), it rolls back its own work and returns "failed, 0 accounts". DELCUS skips the account step, deletes the customer, writes the audit row and returns success. The screen says the customer and their accounts were deleted. Every account row is still in Db2, owned by a customer that no longer exists.
- If DELACC's DELETE fails ([DELACC.cbl lines 438-448](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/DELACC.cbl#L438-L448)), the same thing happens for that account. On a deadlock (SQLCODE -911), Db2 has also undone the account deletes that had already worked in this task, so every account can be left behind while the customer delete is committed.

**The sibling that gets it right:** CREACC makes the same INQACCCU call and checks the result ([CREACC.cbl lines 371-373](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L371-L373)). That one difference is what made the finding easy to argue.

**The fix:**

- After the INQACCCU LINK, fail the delete if its success flag is 'N'.
- In the account loop, stop at the first DELACC failure, then roll back (EXEC CICS SYNCPOINT ROLLBACK) or abend before the customer is deleted, and return "failed" to the caller.

The same logic is in the original CBSA [DELCUS.cbl](https://github.com/cicsdev/cics-banking-sample-application-cbsa/blob/417334533178ab6e753cc64b0e0e5cf0b4952704/src/base/cobol_src/DELCUS.cbl#L247-L337), without the DISPLAY lines.

## Finding 2 (minor): a failed account create still bumps the counters

In CREACC, the account number and the account count live in a CONTROL table. Both are increased by 1 ([lines 594](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L594) and [778](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L778)) before the account row is inserted. If the INSERT fails ([lines 949-956](https://github.com/IBM/Bank-of-Z/blob/d61b8b9954413cf313bb565aee8c63848496c4e9/src/base/cics/cobol/CREACC.cbl#L949-L956)), CREACC returns failure code 7 normally, with no rollback, and the increases are committed when the task ends. The account count is now one too high.

The impact is small: nothing in the estate reads that count, and a skipped account number does no harm. We mentioned it in the same issue. The fix is to roll back on the INSERT failure, or to increase the count only after the INSERT works, which is what CRECUST does for customers.

## What we read and left alone

- **Locks:** CREACC and CRECUST release their named-counter ENQ, or abend, on every error path. DELCUS's READ UPDATE is always followed by a DELETE or an abend.
- **XFRFUN:** the two-account transfer rolls back or abends if the second update fails.
- **Audit-row inserts:** a failure always abends. The customer file is defined as recoverable, so the abend backs out the VSAM change too.
- **Possible lost update (not counted):** DBCRFUN and XFRFUN read a balance, work out the new value in COBOL, and write it back. The plan is bound with uncommitted read, so two tasks posting to the same account at the same moment could overwrite each other. That is a timing question we can't settle without running it, so we left it out.

## Counts

27 leads read → 3 confirmed (2 distinct problems) / 2 by design / 2 handled elsewhere / 20 noise → 1 issue filed, [IBM/Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381).


<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate; every finding traced by hand in the source. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
