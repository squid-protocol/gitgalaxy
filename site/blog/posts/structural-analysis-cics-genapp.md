---
title: "Structural Analysis of cics-genapp"
date: 2026-12-16
description: "IBM's CICS general insurance sample has seven new error-handling defects: unchecked updates, a VSAM copy that drifts from Db2, a request that runs after being rejected, a loop that never ends. Filed as cicsdev/cics-genapp#24."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 2
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-genapp/tree/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa"><code>cicsdev/cics-genapp</code></a> at <code>f6f3f4b</code> (current HEAD). Upstream issue: <a href="https://github.com/cicsdev/cics-genapp/issues/24"><code>cicsdev/cics-genapp#24</code></a>. Related existing issue: <a href="https://github.com/cicsdev/cics-genapp/issues/21"><code>#21</code></a>.
</div>

## What we scanned

We scanned GenApp at commit f6f3f4b, the current HEAD. The passes flagged 87 of its 92 units, and we read 51 lead rows (24 identical copies of one error-logging paragraph count as one row). Eighteen rows were confirmed. They come down to eight defects, one of which someone else had already reported as #21. The method is on the [series page](/blog/cics-structural-analysis/).

## What it does

GenApp, the general insurance application, simulates an insurer that keeps customers and four kinds of policy: endowment, house, motor and commercial. It began as an IBM SupportPac (the README still lists CICS TS 4.1 as the minimum) and has been on GitHub since 2020. IBM's documentation uses it as the base for scenarios on web services, workload simulation and CICSPlex SM. The README is frank that it "is designed to simulate the flow of an application, some aspects of the application architecture do not use best practices."

## Architecture

The 31 programs follow one naming pattern, lgXYYnn, where X is a (add), i (inquire), u (update) or d (delete).

- **Test screens.** LGTESTC1 for customers and LGTESTP1 to 4 for policies, each a 3270 screen.
- **Front ends.** Seven programs (LGACUS01, LGAPOL01 and so on) check the request and LINK onward. Several are also published as web services.
- **Db2 back ends.** Eight programs write the CUSTOMER, CUSTOMER_SECURE and POLICY tables, plus one table per policy type.
- **VSAM back ends.** Seven programs keep a copy of each customer and policy in two files, KSDSCUST and KSDSPOLY. Each Db2 program LINKs to its VSAM partner after its own work.
- **Support.** LGSTSQ writes error messages to a queue; a few more handle setup and statistics.

Both files are defined with `LOG(UNDO)` in their [install job](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/cntl/adef121.jcl#L15-L52), so an abend or a rollback undoes VSAM changes as well as Db2 ones. Who rolls back matters. The test screens roll back when an add or delete fails. Nothing rolls back after an update, and the web services never roll back. A path that fails and then returns normally commits whatever it did.

## What could be improved, and why

### Already reported

[#21](https://github.com/cicsdev/cics-genapp/issues/21), filed in October 2026, describes the most visible bug. LGUPDB01's CLOSE-PCURSOR sets the return code to '00' whenever the cursor closes cleanly, which wipes out the return codes 02 and 01 set before it ([lines 365-380](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupdb01.cbl#L365-L380)). Our sibling pass found it too, and we linked to #21 instead of repeating it.

### Seven new defects (filed as #24)

| # | Program | What goes wrong | Fix |
|---|---|---|---|
| 1 | [LGUPDB01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupdb01.cbl#L318-L342) | The UPDATE POLICY result is never tested | Test SQLCODE after the UPDATE |
| 2 | [LGUCDB01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgucdb01.cbl#L134-L139) | Updates the VSAM copy even after the Db2 update failed | LINK only on '00' |
| 3 | [LGAPVS01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgapvs01.cbl#L142-L147) | A failed VSAM write returns '80' quietly; the policy stays in Db2 | Abend, as LGACVS01 does |
| 4 | [LGUPOL01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupol01.cbl#L139-L143) | An unknown request is marked '99', then run anyway | RETURN after setting '99' |
| 5 | [LGIPDB01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgipdb01.cbl#L849-L850) | Cursor loops end only on a positive SQLCODE | Loop until SQLCODE is not 0 |
| 6 | [LGACDB01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgacdb01.cbl#L186-L192) | The password-row result is ignored | Check the return code |
| 7 | [LGDPDB01](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgdpdb01.cbl#L195-L201) | "No row" (+100) is treated as an error, against its own comment | Accept +100 |

The first is the plainest. In LGUPDB01 an UPDATE of the POLICY row is followed straight away by a SELECT that reads back the new timestamp, and the only SQLCODE test comes after the SELECT:

```cobol
               EXEC SQL
                 UPDATE POLICY
                   SET ISSUEDATE        = :CA-ISSUE-DATE,
                       ...
                   WHERE CURRENT OF POLICY_CURSOR
               END-EXEC

               EXEC SQL
                 SELECT LASTCHANGED
                   INTO :CA-LASTCHANGED
                   FROM POLICY
                   WHERE POLICYNUMBER = :DB2-POLICYNUM-INT
               END-EXEC

               IF SQLCODE NOT EQUAL 0
```

An impossible issue date typed on the screen makes the UPDATE fail with SQLCODE -180 or -181. The SELECT still works, so the program carries on. The policy-type table has already been updated, the POLICY row hasn't, the VSAM record is rewritten with the new details, and the caller gets '00'.

The third shows the sibling argument. LGAPVS01 writes the VSAM copy of a new policy, and LGACVS01 writes the copy of a new customer. Their error branches are identical down to the last line:

```cobol
      * lgapvs01                          * lgacvs01
           If WS-RESP Not = DFHRESP(NORMAL)   If WS-RESP Not = DFHRESP(NORMAL)
             MOVE '80' TO CA-RETURN-CODE         MOVE '80' TO CA-RETURN-CODE
             PERFORM WRITE-ERROR-MESSAGE         PERFORM WRITE-ERROR-MESSAGE
             EXEC CICS RETURN END-EXEC           EXEC CICS ABEND ABCODE('LGV0')
```

The abend backs out the customer's Db2 row. The RETURN lets the policy's Db2 row commit, because LGAPDB01 never looks at the '80' and the web service doesn't roll back. The web client gets an error, the policy exists in Db2 with no VSAM copy, and a retry creates a second policy.

The others in brief. In defect 4, LGUPDB01 resets the '99' to '00' on entry, so a request for an unknown policy type updates POLICY and VSAM and returns success. In defect 5, after a deadlock the rollback closes the cursor and every later FETCH returns -501, so the task loops until CICS purges it. In defect 6 the customer is created without its password row, though nothing in the sample reads that table. Defect 6, and the loop body in defect 5, were read only once; the rest were read twice.

### What we read and left alone

LGAPDB01 runs eight SQL statements with no rollback, which is why the source counts sent us there first. If its second insert fails it abends, and the abend backs out the first. LGUPDB01 rolls back when its read-back fails. Every READ UPDATE in the VSAM programs is followed by a REWRITE or an abend.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate. Leads read against the source by Claude agents; the filed findings read a second time before filing. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
