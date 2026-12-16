---
title: "Structural Analysis of cics-genapp"
date: 2026-12-16
description: "In IBM's CICS general insurance sample, seven paths report success after a failed step or leave Db2 and the VSAM copy out of step, and the VSAM files can't be backed out. Filed as cicsdev/cics-genapp#24."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 2
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: <a href="https://github.com/cicsdev/cics-genapp/tree/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa"><code>cicsdev/cics-genapp</code></a> at <code>f6f3f4b</code> (current HEAD). Upstream issue: <a href="https://github.com/cicsdev/cics-genapp/issues/24"><code>cicsdev/cics-genapp#24</code></a>. Related existing issue: <a href="https://github.com/cicsdev/cics-genapp/issues/21"><code>#21</code></a>.
</div>

GenApp is IBM's general insurance sample. It keeps customers and policies (endowment, house, motor, commercial) in Db2, and keeps a copy of each in a VSAM file. It is built from families of near-identical programs:

- front ends: lgXpol01 and lgXcus01;
- Db2 back ends: lgXpdb01 and lgXcdb01;
- VSAM back ends: lgXpvs01 and lgXcvs01.

Here X is a (add), i (inquire), u (update) or d (delete). Several front ends are also published as SOAP web services.

A sample built from siblings is ideal for this method: when two programs do the same job and only one checks for failure, the gap shows up on its own.

## Process

The method is described in the [series landing page](/blog/cics-structural-analysis/). For GenApp:

- 92 paragraphs were rich enough to compare, 83 of them under CICS, and 87 were flagged by at least one pass.
- We read 51 lead rows. The 24 identical WRITE-ERROR-MESSAGE copies count as one row.
- Result: 18 confirmed rows, which come down to 8 distinct defects; 5 by design, 3 handled elsewhere, 25 noise.

The source counts made the Db2 back ends the first stop. None of the lg*db01 programs issues a rollback; lgapdb01 alone runs eight SQL statements. Two facts then decided most of the verdicts:

- **The VSAM files can't be backed out.** KSDSCUST and KSDSPOLY are defined without a RECOVERY attribute ([cdef121.jcl lines 137-148](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/cntl/cdef121.jcl#L137-L148)), and the CICS default is none. An abend or a rollback undoes Db2 changes, never VSAM changes.
- **The callers differ.** The 3270 test screens roll back when an add or delete fails. The web services don't roll back at all.

So "the program abends, CICS backs it out" protects Db2 only. A VSAM write done before the failure stays.

## Already reported: #21

Someone else had already filed [#21](https://github.com/cicsdev/cics-genapp/issues/21), the most visible GenApp bug. LGUPDB01's CLOSE-PCURSOR sets the return code to '00' whenever the cursor closes cleanly, wiping out the "someone else changed this policy" ('02') and "fetch failed" ('90') codes set before it ([lines 365-380](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupdb01.cbl#L365-L380)):

```cobol
       CLOSE-PCURSOR.
           EXEC SQL
             CLOSE POLICY_CURSOR
           END-EXEC.

           Evaluate SQLCODE
             When 0
               MOVE '00' TO CA-RETURN-CODE
```

Our pass found it too. We left it out of our issue and linked to #21 instead.

## The seven new defects (filed as #24)

| # | Program | What goes wrong | What the caller sees |
|---|---|---|---|
| 1 | LGUPDB01 | The UPDATE POLICY statement's SQLCODE is never tested | Child table updated, POLICY row not, VSAM rewritten, '00' |
| 2 | LGUCDB01 | Links to the VSAM update even after the Db2 update failed | VSAM has the new customer details, Db2 the old |
| 3 | LGAPVS01 | Returns '80' normally on a failed VSAM write; its sibling LGACVS01 abends | Via the web service: Db2 policy with no VSAM record; a retry adds a duplicate policy |
| 4 | LGUPOL01 | Unknown request ID sets '99' but still runs the update | '01UCOM' updates POLICY and VSAM, not COMMERCIAL, and returns '00' |
| 5 | LGIPDB01 | Cursor loops stop only on a positive SQLCODE | After -911 the task loops until CICS purges it |
| 6 | LGACDB01 | Password insert result ignored | Customer created with no security row, success returned |
| 7 | LGDPDB01 | +100 (no row) treated as an error, against its own comment | False error when deleting a policy that is already gone |

### 1. The update that is never checked

In LGUPDB01, the UPDATE POLICY statement is followed directly by a SELECT that reads back the new timestamp. The only SQLCODE test comes after the SELECT ([lines 318-342](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupdb01.cbl#L318-L342)):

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

An invalid issue or expiry date typed on the screen makes the UPDATE fail (SQLCODE -180 or -181). The SELECT still works, so the program carries on:

- the type-specific table has already been updated;
- the POLICY row is unchanged;
- LGUPVS01 rewrites the VSAM record;
- the caller gets '00'.

**Fix:** test SQLCODE straight after the UPDATE.

### 2 and 3. The VSAM copy drifts from Db2

LGUCDB01 updates the customer in Db2, then links to LGUCVS01 to update the VSAM copy, without checking whether the Db2 step worked ([lines 134-139](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgucdb01.cbl#L134-L139)).

LGAPVS01, the VSAM half of "add policy", reports a failed write by returning '80' normally ([lines 142-147](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgapvs01.cbl#L142-L147)). Its sibling LGACVS01, the VSAM half of "add customer", abends in the same place ([lines 75-81](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgacvs01.cbl#L75-L81)):

```cobol
      * lgapvs01                          * lgacvs01
           If WS-RESP Not = DFHRESP(NORMAL)   If WS-RESP Not = DFHRESP(NORMAL)
             MOVE '80' TO CA-RETURN-CODE         MOVE '80' TO CA-RETURN-CODE
             PERFORM WRITE-ERROR-MESSAGE         PERFORM WRITE-ERROR-MESSAGE
             EXEC CICS RETURN END-EXEC           EXEC CICS ABEND ABCODE('LGV0')
```

The abend backs out the customer's Db2 insert. The RETURN leaves the policy's Db2 insert to be committed, and LGAPDB01 never looks at the '80'. Through the add-policy web service, the client gets an error, the policy exists in Db2 with no VSAM record, and a retry creates a second policy.

**Fix:** link to the VSAM program only when the Db2 step returned '00', and make LGAPVS01 abend like LGACVS01.

### 4 to 7, briefly

- **LGUPOL01** ([lines 139-143](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgupol01.cbl#L139-L143)) marks an unknown request '99' and then runs the update anyway. LGUPDB01 resets the code to '00' on entry.
  - **Fix:** RETURN right after setting '99'.
- **LGIPDB01** ([lines 849-850 and 932-933](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgipdb01.cbl#L849-L850)) loops `Until SQLCODE > 0`. A negative code never ends the loop.
  - **Fix:** loop until `SQLCODE NOT = 0`.
- **LGACDB01** ([lines 186-192](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgacdb01.cbl#L186-L192)) links to LGACDB02 for the password row and ignores the result.
  - **Fix:** check the return code.
- **LGDPDB01** ([lines 195-201](https://github.com/cicsdev/cics-genapp/blob/f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa/base/src/lgdpdb01.cbl#L195-L201)) says in a comment that +100 counts as success, then treats every non-zero code as an error.
  - **Fix:** accept +100.

## What we read and left alone

- **lgapdb01, second insert:** if the second insert fails (the endowment row after the policy row), the program abends LGSQ, which backs out the policy row. That is the question the source counts raised first, and it is fine.
- **Locks:** every READ UPDATE in the VSAM programs is followed by a REWRITE or an abend. The ENQ/DEQ pairs in lgicvs01 and lgtestc1 are balanced, with RESP checked in between.
- **Held back:** an endowment padding length that could overrun its field, but only under a non-default compiler option (TRUNC(BIN)).

## Counts

51 lead rows read → 18 confirmed rows (8 distinct defects) / 5 by design / 3 handled elsewhere / 25 noise → 1 already reported ([#21](https://github.com/cicsdev/cics-genapp/issues/21)), 7 filed as [#24](https://github.com/cicsdev/cics-genapp/issues/24).


<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate; every finding traced by hand in the source. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
