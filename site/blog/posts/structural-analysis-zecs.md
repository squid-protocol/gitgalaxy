---
title: "Structural Analysis of zECS"
date: 2026-12-16
description: "The README of zECS, a key/value cache from walmartlabs that runs in CICS, promises keys never live more than 24 hours. In a stand-alone install the background expiry deletes nothing. Eight defects, recorded but not filed: the repo takes no issues."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 3
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/walmartlabs/zECS/tree/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02"><code>walmartlabs/zECS</code></a> at <code>6d6bcbb</code> (2017, the current HEAD). The repository has issues turned off, so nothing here has been filed.
</div>

## What we scanned

We scanned zECS at commit 6d6bcbb, its last commit, from 2017. The passes flagged 46 of its 52 units, and the estate is small enough that we read all 46. Eight were confirmed. The method is on the [series page](/blog/cics-structural-analysis/).

## What it does

zECS (z/OS Enterprise Caching System) is a key/value cache that runs inside CICS, published by Walmart Labs in 2016 and 2017. Clients store, read and delete values over HTTP. Keys run up to 255 bytes and values up to 3.2 MB. The [README](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/README.md) promises a background expiry process and says that "keys will never live more than 24 hours." An optional mode replicates every change to a partner site.

## Architecture

There are five COBOL programs and two small Assembler ones.

- **ZECS001** is the HTTP service: GET, POST, PUT and DELETE.
- **ZECS000** is the background expiry task, the sweeper. ZECSPLT starts it when CICS starts, and it restarts itself every 500 deletes.
- **ZECS003** clears a whole instance, and **ECS001** is a terminal test program.

Each instance keeps three VSAM files: a key file, a data file of segments of up to 32,000 bytes, and an expiry control file. A large value spans several segments. Replication is configured by a CICS document template, ZC##DC, that names the partner site.

Almost every CICS command uses NOHANDLE: 55 of 56 in ZECS001 and 32 of 34 in ZECS000. NOHANDLE tells CICS not to abend on an error, so the program must test EIBRESP itself before the next command overwrites it. Most of the defects are places where that test is missing, or where an old response is tested by mistake.

## What could be improved, and why

### In a stand-alone install, the sweeper deletes nothing

Before deleting an expired value, the sweeper reads the ZC##DC template to find out whether to tell a partner site ([7000-GET-URL](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS000.cbl#L574-L612)). If the template is missing, the code falls back to stand-alone mode, as it should:

```cobol
       7000-GET-URL.
           EXEC CICS DOCUMENT CREATE DOCTOKEN(DC-TOKEN)
                TEMPLATE(ZECS-DC)
                NOHANDLE
           END-EXEC.
           ...
           IF  EIBRESP NOT EQUAL DFHRESP(NORMAL)
           OR  DC-LENGTH LESS THAN TEN
           OR  DC-LENGTH EQUAL            TEN
               MOVE ACTIVE-SINGLE                 TO DC-TYPE.
```

EIBRESP still holds the template error, though, and the caller gates every step on it, including the final delete ([3000-DEPLICATE](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS000.cbl#L442-L469)):

```cobol
           IF  EIBRESP EQUAL DFHRESP(NORMAL)
           OR  EIBRESP EQUAL DFHRESP(LENGERR)
           IF  WEB-STATUS-CODE EQUAL HTTP-STATUS-201
           AND WEB-STATUS-ABSTIME NUMERIC
               PERFORM 3100-UPDATE-ABS        THRU 3100-EXIT
           ELSE
               PERFORM 3200-DELETE            THRU 3200-EXIT.
```

There is no END-IF, so the ELSE belongs to the inner IF. When the outer test fails, neither branch runs.

The [installation guide](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Installation.md#L214-L229) describes the ZC##DC job only under "Replication", so a single-site install has no reason to create it. Expired keys still vanish when a client reads them, because ZECS001 checks the time-to-live on every GET and deletes an expired key there ([3310-CHECK-TTL](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS001.cbl#L1064-L1081)). A key that is never read again stays forever. The files fill, and writes start to fail.

The fix is to give DOCUMENT CREATE its own RESP field and to gate the delete on DC-TYPE. The install guide should say the template is needed in every mode.

### The sweeper can delete a value a client just stored

The sweeper reads an expired data segment without a lock, then deletes the key record named in that segment ([3200-DELETE](https://github.com/walmartlabs/zECS/blob/6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02/Source/ZECS000.cbl#L518-L539)). It never checks that the key record still points at this segment. In between, a client can GET the key, get 204 (expired), and POST a fresh value. ZECS001 points the key record at a new segment and answers 200. The sweeper then deletes the key record, and the next GET returns 204 for a value the cache had just accepted.

<figure>
<svg viewBox="0 0 690 340" width="100%" role="img" aria-label="Race in zECS: the sweeper reads an expired segment without a lock; a client gets 204, posts a new value and gets 200; the sweeper then deletes the key record, so the next GET returns 204." font-family="system-ui,sans-serif"><defs><marker id="Z" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#b7c1ca"/></marker><marker id="ZM" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#ffb020"/></marker><marker id="ZA" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#00f3ff"/></marker></defs><rect x="20" y="10" width="120" height="48" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="80.0" y="30" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">Client</text><text x="80.0" y="47" text-anchor="middle" fill="#8a97a3" font-size="12">HTTP</text><line x1="80" y1="58" x2="80" y2="330" stroke="#8a97a3" stroke-width="1" stroke-dasharray="3 4"/><rect x="190" y="10" width="120" height="48" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="250.0" y="30" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">ZECS001</text><text x="250.0" y="47" text-anchor="middle" fill="#8a97a3" font-size="12">service</text><line x1="250" y1="58" x2="250" y2="330" stroke="#8a97a3" stroke-width="1" stroke-dasharray="3 4"/><rect x="370" y="10" width="120" height="48" rx="6" fill="#0d1018" stroke="#00f3ff" stroke-width="1.2"/><text x="430.0" y="30" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">Files</text><text x="430.0" y="47" text-anchor="middle" fill="#8a97a3" font-size="12">key + data</text><line x1="430" y1="58" x2="430" y2="330" stroke="#8a97a3" stroke-width="1" stroke-dasharray="3 4"/><rect x="550" y="10" width="120" height="48" rx="6" fill="#0d1018" stroke="#ffb020" stroke-width="1.2"/><text x="610.0" y="30" text-anchor="middle" fill="#e8eef2" font-size="14" font-family="ui-monospace,Menlo,monospace">ZECS000</text><text x="610.0" y="47" text-anchor="middle" fill="#8a97a3" font-size="12">sweeper</text><line x1="610" y1="58" x2="610" y2="330" stroke="#8a97a3" stroke-width="1" stroke-dasharray="3 4"/><line x1="610" y1="92" x2="434" y2="92" stroke="#ffb020" stroke-width="1.4" marker-end="url(#ZM)"/><text x="520.0" y="86" text-anchor="middle" fill="#ffb020" font-size="12">1. read expired A (no lock)</text><line x1="80" y1="130" x2="246" y2="130" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#Z)"/><text x="165.0" y="124" text-anchor="middle" fill="#b7c1ca" font-size="12">2. GET key</text><line x1="250" y1="160" x2="84" y2="160" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#Z)"/><text x="165.0" y="154" text-anchor="middle" fill="#b7c1ca" font-size="12">204, expired</text><line x1="80" y1="200" x2="246" y2="200" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#Z)"/><text x="165.0" y="194" text-anchor="middle" fill="#b7c1ca" font-size="12">3. POST new value</text><line x1="250" y1="225" x2="426" y2="225" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#Z)"/><text x="340.0" y="219" text-anchor="middle" fill="#b7c1ca" font-size="12">key now points at segment B</text><line x1="250" y1="250" x2="84" y2="250" stroke="#b7c1ca" stroke-width="1.4" marker-end="url(#Z)"/><text x="165.0" y="244" text-anchor="middle" fill="#b7c1ca" font-size="12">200 OK</text><line x1="610" y1="285" x2="434" y2="285" stroke="#ffb020" stroke-width="1.4" marker-end="url(#ZM)"/><text x="520.0" y="279" text-anchor="middle" fill="#ffb020" font-size="12">4. delete key from A</text><line x1="80" y1="320" x2="246" y2="320" stroke="#ffb020" stroke-width="1.4" marker-end="url(#ZM)"/><text x="165.0" y="314" text-anchor="middle" fill="#ffb020" font-size="12">5. GET key: 204, value gone</text></svg>
<figcaption>The race between the sweeper and a client. Step 4 deletes the key record even though it now points at the value stored in step 3.</figcaption>
</figure>

The fix is to read the key record for update and delete it only if it still points at the expired segment.

### Six smaller ones

| # | Where | What goes wrong |
|---|---|---|
| 3 | ZECS001 3300-READ-FILE | With last-access-time mode on, the REWRITE's response hides the READ's "not found", so the client gets 507 instead of 204. |
| 4 | ZECS000 2000-READ-FILE | Last-access-time refreshes only the first segment, so values over 32,000 bytes expire on schedule however often they are read. |
| 5 | ZECS001 8200, 4600, 5400 | Replication to the partner is never checked or logged. The client gets 200 and the partner keeps the old value. |
| 6 | ZECS000 7200-WEB-CONVERSE (lines 642-688) | While the partner keeps failing, each expired record opens a web session that is never closed. |
| 7 | ZECS003 | A synchronous clear-all returns 200 after a scan error or failed deletes. |
| 8 | ZECSPLT 2200-START | The START of the sweeper is unchecked, but "zECS start" is logged anyway. |

The fix is the same each time: give each command a RESP field, test it, and act on it. Only the first finding was read twice; the other seven were read once.

### What we read and left alone

ECS001 looked like the replication client, from its name and its unchecked web commands, but it is a terminal test program and checks every response. The sweeper's ENQ has no DEQ, which is fine, because a task-scoped ENQ is released when the task ends.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate. Leads read against the source by Claude agents; the first finding read a second time. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
