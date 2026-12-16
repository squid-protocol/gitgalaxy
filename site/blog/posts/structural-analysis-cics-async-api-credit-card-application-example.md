---
title: "Structural Analysis of cics-async-api-credit-card-application-example"
date: 2026-12-16
description: "IBM's CICS async API demo writes one credit check twice, in parallel and in sequence, with error handling removed on purpose. A typo in the README's setup makes the sequential version report SUCCESS with a blank field on every run."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 5
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-async-api-credit-card-application-example/tree/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb"><code>cicsdev/cics-async-api-credit-card-application-example</code></a> at <code>c32c52f</code> (the current HEAD). The repository is archived, so nothing here can be filed.
</div>

## What we scanned

We scanned the repository at commit c32c52f. It has 10 small COBOL programs, so we read all of them, plus the README, the companion article and the CICS bundle definitions. The passes flagged 8 of its 9 units. One was confirmed, and reading the two parent programs side by side turned up one more. The method is on the [series page](/blog/cics-structural-analysis/).

## What it does

The sample is IBM's worked example of the CICS asynchronous API, on GitHub since 2016 and archived after a last update in December 2025. It runs one credit-card application check two ways and shows that the parallel version finishes sooner. Both parents open with the same warning, "FOR SIMPLICITY OF EXPLANATION, ALL ERROR HANDLING IS REMOVED" ([ASYNCPNT line 62](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/ASYNCPNT.cbl#L62), [SEQPNT line 63](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/SEQPNT.cbl#L63)). The [companion article](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/doc/Async%20vs%20Sequential%20processing.md) says that leaving out the completion check "is very bad of us (don't try this at home, kids)".

## Architecture

- **SEQPNT** calls each step in turn with LINK.
- **ASYNCPNT** starts the same steps as child tasks with RUN TRANSID and collects each result with FETCH CHILD.
- **The children** are stubs that wait a moment and return canned data. GETNAME and GETADDR look up the customer, CRDTCHK runs the credit check, CSSTATUS works out how important the customer is (by LINKing to GETPOL and GETSPND), and UPDCSDB updates a cache. CSSTATS2 is a parallel variant of CSSTATUS.

Parents and children pass data in containers on a CICS channel instead of a COMMAREA.

## What could be improved, and why

### The README's setup breaks the sequential version

The README's hand-written resource definitions define `PROGRAM(CSSTATS)` ([README line 35](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/README.md?plain=1#L35)), but SEQPNT links to `CSSTATUS` ([lines 254-292](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/SEQPNT.cbl#L254-L292)). The LINK has a RESP field, so a missing program doesn't abend, and nothing tests the RESP:

```cobol
           EXEC CICS LINK PROGRAM ( CSSTATUS )
                          CHANNEL ( MYCHANNEL )
                          RESP    ( COMMAND-RESP )
                          RESP2   ( COMMAND-RESP2 )
           END-EXEC
```

Anyone who sets the sample up from the README, with program autoinstall off, gets SUCCESS and a blank customer importance on every run of the sequential transaction. The CICS bundle in the repository spells the name correctly, so installing from the bundle works. The fix is to correct the README to CSSTATUS and test COMMAND-RESP after each LINK.

### Each parent hides a different failure

The parallel parent stores each child's completion status in CHILD-RETURN-STATUS and never reads it ([MAINLINE](https://github.com/cicsdev/cics-async-api-credit-card-application-example/blob/c32c52fcfd8d587b352f67959a5dfb0d11dbd8bb/src/ASYNCPNT.cbl#L246-L368)). If a child abends before writing its result, FETCH CHILD still completes, the GET CONTAINER that follows fails unchecked, and the program reports SUCCESS with an empty field. The sequential parent is the mirror image. A child abend comes back through the LINK and is visible, but a LINK that can't run is silent.

| Failure | ASYNCPNT (parallel) | SEQPNT (sequential) |
|---|---|---|
| Child can't be started or linked to | abends (visible) | SUCCESS, blank field |
| Child abends while running | SUCCESS, blank field | abend comes back through LINK (visible) |

The authors removed this handling on purpose and said so, and we count only the ASYNCPNT gap as confirmed. The companion article itself says to test the status that FETCH CHILD returns. Doing that would mean testing COMPSTATUS after each FETCH CHILD, testing RESP after each GET CONTAINER, and setting APPLICATION-FAILED, a field the program declares and never uses. Both findings were read twice.

### What we read and left alone

CSSTATS2 starts two children and never fetches them, which CICS allows, and the stub never uses their results. Account numbers are never validated, by design: every ID maps to the same stub customer, as the README says.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate. Leads read against the source by Claude agents; both findings read a second time. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
