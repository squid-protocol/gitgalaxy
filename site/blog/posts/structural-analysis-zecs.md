---
title: "Structural Analysis of zECS"
date: 2026-12-16
description: "Walmart's CICS key/value cache never expires keys in a stand-alone install, can delete a value a client just stored, and never checks replication to its partner site. Eight defects, recorded but not filed: the repo takes no issues."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 3
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/walmartlabs/zECS/tree/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02"><code>walmartlabs/zECS</code></a> at <code>6d6bcbb</code> (2017, the current HEAD). The repository has issues turned off, so nothing here has been filed.
</div>

zECS (z/OS Enterprise Cache Service) is a key/value cache that runs inside CICS. Clients POST, GET and DELETE values over HTTP. Values live in two VSAM files: a key file, and a data file holding up to 32,000 bytes per segment. An expiry task (the "sweeper") deletes values whose time-to-live has passed. An optional replication mode copies every change to a partner site. The README promises keys never live longer than 24 hours.

It is small (five COBOL programs and two Assembler ones), but it does real work: concurrent clients, timed expiry, two-site replication. That makes its error handling matter more than in a demo.

## Process

The method is described in the [series landing page](/blog/cics-structural-analysis/). For zECS:

- 52 paragraphs were rich enough to compare, 49 of them under CICS, and 46 were flagged by at least one pass.
- We read all 46. Result: 8 confirmed, 4 by design, 5 handled elsewhere, 29 noise.

The source counts made zECS stand out at once. Almost every CICS command uses NOHANDLE: 55 of 56 in ZECS001, and 32 of 34 in ZECS000. NOHANDLE tells CICS not to abend on an error, so the program must test EIBRESP itself, straight away, before the next command overwrites it. Most of the confirmed defects are places where that test is missing, or where an old response is tested by mistake.

The files are also defined with RECOVERY(NONE). A rollback in zECS undoes nothing in the files.

## Finding 1: a stand-alone install never expires anything

**Where:** ZECS000, [7000-GET-URL and 3000-DEPLICATE](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS000.cbl#L443-L467). **Severity:** high for stand-alone installs.

Before deleting an expired value, the sweeper reads a document template, ZC##DC, to find out whether this instance replicates to a partner site:

```cobol
       7000-GET-URL.
           EXEC CICS DOCUMENT CREATE DOCTOKEN(DC-TOKEN)
                TEMPLATE(ZECS-DC)
                NOHANDLE
           END-EXEC.
           ...
           IF  EIBRESP NOT EQUAL DFHRESP(NORMAL)
           OR  DC-LENGTH LESS THAN TEN
               MOVE ACTIVE-SINGLE                 TO DC-TYPE.
```

If the template is missing, the code correctly falls back to stand-alone mode. But EIBRESP still holds the template error, and every step of 3000-DEPLICATE is gated on EIBRESP, including the final delete:

```cobol
           IF  EIBRESP EQUAL DFHRESP(NORMAL)
           OR  EIBRESP EQUAL DFHRESP(LENGERR)
           IF  WEB-STATUS-CODE EQUAL HTTP-STATUS-201
           AND WEB-STATUS-ABSTIME NUMERIC
               PERFORM 3100-UPDATE-ABS        THRU 3100-EXIT
           ELSE
               PERFORM 3200-DELETE            THRU 3200-EXIT.
```

There is no END-IF, so the ELSE belongs to the inner IF. When the outer test fails, neither branch runs, and 3200-DELETE is never reached.

The [installation guide](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Installation.md) describes the ZC##DC job only under "Replication", although one of its settings (A1) means stand-alone. Someone setting up a single site has no reason to run it. Their expired keys are never deleted, the files slowly fill, and once they are full every POST and PUT fails with HTTP 507.

**Fix:** reset EIBRESP to NORMAL after falling back to stand-alone mode, or gate the delete on DC-TYPE rather than on the last response code. The install guide should also say the template is needed in every mode.

## Finding 2: the sweeper can delete a value a client just stored

**Where:** ZECS000, [3200-DELETE](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS000.cbl#L518-L527). **Severity:** medium (data loss after an HTTP 200).

The sweeper reads an expired data segment without a lock. It then deletes the key record using the user key stored in that segment. It never checks that the key record still points at this segment. Meanwhile, a client can do the usual cache-aside dance: GET returns 204 (expired), so the client POSTs a fresh value, and ZECS001 points the key record at a new segment and answers 200. Then the sweeper deletes the key record, which now points at the fresh value. The next GET returns 204 for a value the cache had just accepted.

The same thing happens without a race when a POST fails partway, because segments already written stay behind (the files are not recoverable). When those orphans expire, the sweeper deletes whatever value is live under that key.

**Fix:** before deleting the key record, read it for update and delete it only if it still points at the expired segment's id.

## Findings 3 to 8, briefly

| # | Where | What goes wrong | Severity |
|---|---|---|---|
| 3 | ZECS001 3300-READ-FILE (lines 1010-1056) | With last-access-time (LAT) mode on: the REWRITE's response hides the READ's "not found", so the client gets 507 instead of 204. The timestamp is refreshed before the expiry check, so an expired key is served and renewed. | low to medium |
| 4 | ZECS000 2000-READ-FILE (lines 411-431) | LAT refreshes only the first segment, but the sweeper checks every segment. Values over 32,000 bytes expire one TTL after they were written, however often they are read. | low to medium |
| 5 | ZECS001 8200 / 4600 / 5400 | Replication to the partner (WEB OPEN, CONVERSE, the HTTP status) is never checked or logged. The client gets 200 and the partner keeps serving the old or deleted value. | medium in two-site mode |
| 6 | ZECS000 7200 (lines 448-462) | While the partner keeps failing, every expired record opens a web session that is never closed, and nothing is deleted locally. | low |
| 7 | ZECS003 (lines 249-295) | A synchronous clear-all returns 200 after a scan error or failed deletes. | low |
| 8 | ZECSPLT 2200-START (lines 126-143) | The START of the sweeper is not checked, but "zECS start" is still written to the log and the console. | low |

The fixes follow one pattern: test EIBRESP right after each NOHANDLE command and act on it (retry, log, or return an error status), and don't let a later command's response stand in for an earlier one.

## What we read and left alone

- **ECS001** looked like the replication client from its name and its unchecked WEB commands. It is a terminal test program, and it checks every response.
- **ENQ without DEQ in ZECS000:** fine. The ENQ is task-scoped, so CICS releases it when the task ends.
- **9900-WRITE-CSSL and 9999-GET-URL:** never called.

## Counts

46 leads read → 8 confirmed / 4 by design / 5 handled elsewhere / 29 noise → not filed (issues disabled; no commits since 2017).

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate; every finding traced by hand in the source. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
