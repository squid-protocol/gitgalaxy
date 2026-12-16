---
title: "Structural Analysis of cics-async-api-credit-card-application-example"
date: 2026-12-16
description: "IBM's CICS async API demo writes one credit check twice, in parallel and in sequence. Each version reports SUCCESS with blank data on a different failure, and the README's setup triggers one of them."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 5
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-async-api-credit-card-application-example/tree/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb"><code>cicsdev/cics-async-api-credit-card-application-example</code></a> at <code>c32c52f</code> (the current HEAD). The repository is archived, so nothing here can be filed.
</div>

This sample shows off the CICS asynchronous API. One credit-card application check is written twice:

- **SEQPNT** calls each step in turn with LINK: get the name, get the address, run the credit check, look up the customer's importance, update a cache.
- **ASYNCPNT** starts the same steps as child tasks with RUN TRANSID and collects their results with FETCH CHILD.

The child programs are stubs that wait a moment and return canned data, so the parallel version visibly finishes faster.

Two programs written to do the same job, side by side, are exactly what sibling comparison needs.

## Process

The method is described in the [series landing page](/blog/cics-structural-analysis/). The estate is tiny (10 COBOL programs), so we read all of them, the README, the companion article and the CICS bundle definitions:

- 9 paragraphs were rich enough to compare, all under CICS, and 8 were flagged.
- Result: 1 confirmed, 3 by design, 4 noise. One more defect turned up while reading, outside the lead list.

The source counts showed RUN TRANSID and LINK without RESP. On reading, those are fine: if a child can't be started, the parent abends there and then. The real gaps were in what happens after a child has run.

## Finding 1: a child that fails is reported as SUCCESS

**Where:** ASYNCPNT, [MAINLINE](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/ASYNCPNT.cbl#L246-L368).

Every FETCH CHILD asks CICS for the child's completion status, which can be normal, abend, security failure and so on. The status is stored in CHILD-RETURN-STATUS and never read. If a child abends before it writes its result container, the FETCH still completes normally. The GET CONTAINER that follows fails, but its RESP is not tested either. The result field keeps its initial spaces, and the program ends with:

```cobol
      * Would normally check completion status of the child here
           ...
           MOVE APPLICATION-SUCCESS TO APPLICATION-RESULT
           MOVE APPLICATION-SUCCESS TO RESULT-TEXT
```

Both the terminal and the web service report a credit application as successful, with no credit score.

The authors say up front that this is deliberate. The program header reads "FOR SIMPLICITY OF EXPLANATION, ALL ERROR HANDLING IS REMOVED" ([line 62](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/ASYNCPNT.cbl#L62)), and the field APPLICATION-FAILED is declared but never used. We count it as confirmed because the behaviour is real. But it is documented, and the README doesn't promise more.

**Fix:** after each FETCH CHILD, test COMPSTATUS against DFHVALUE(NORMAL), and test the GET CONTAINER RESP. On either failure, set APPLICATION-FAILED and say which step failed.

## Finding 2: the sequential version fails silently the other way round

**Where:** SEQPNT, [lines 254-292](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/SEQPNT.cbl#L254-L292). Not in the lead list; found by comparing the two parents.

SEQPNT is the mirror image. A child that abends is visible here, because the abend comes back through the LINK. But a LINK that can't run at all (program not defined, not authorised) only sets the RESP field, and nothing tests it:

```cobol
           EXEC CICS LINK PROGRAM ( CSSTATUS )
                          CHANNEL ( MYCHANNEL )
                          RESP    ( COMMAND-RESP )
                          RESP2   ( COMMAND-RESP2 )
           END-EXEC
```

The program carries on and reports SUCCESS with a blank field.

This one has a concrete trigger. The README's hand-written resource definitions define `PROGRAM(CSSTATS)` ([README line 35](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/README.md)), but SEQPNT links to `CSSTATUS`. Anyone who sets the sample up from the README, with program autoinstall off, gets SUCCESS and a blank customer importance on every run of the sequential transaction. The CICS bundle in the repo defines the name correctly, so installing from the bundle works.

**Fix:** correct the README definition to CSSTATUS, and test COMMAND-RESP after each LINK and GET CONTAINER.

## The comparison in one table

| Failure | ASYNCPNT (parallel) | SEQPNT (sequential) |
|---|---|---|
| Child can't be started or linked to | abends (visible) | **SUCCESS, blank field** |
| Child abends while running | **SUCCESS, blank field** | abend comes back through LINK (visible) |

Neither parent handles child failure, and each is silent on the case the other one makes visible. A demo of the async API is a good place to show how its error statuses are meant to be used.

## What we read and left alone

- **CSSTATS2** starts two children and never fetches them. That is allowed, and the stub never uses their results.
- **Account numbers are never validated:** by design. Any ID maps to the same stub customer, as the README says.
- **The child programs:** the parent always supplies their input container, and they hold no locks or other resources.

## Counts

8 leads read → 1 confirmed / 3 by design / 0 handled elsewhere / 4 noise, plus 1 defect found outside the lead list → not filed (archived).

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate; every finding traced by hand in the source. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
