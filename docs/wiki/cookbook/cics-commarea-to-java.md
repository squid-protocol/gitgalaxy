---
title: "CICS COMMAREA to Java: Typed DTOs From Copybooks"
description: "Turn a CICS COMMAREA into a typed Java DTO generated from its copybook, with every program that reads it cited, and port the programs that pass it."
---
# CICS COMMAREA to Java: Typed DTOs From Copybooks

## The problem

A CICS program hands state to the next program, or to its own next run, in a COMMAREA: a block of bytes passed on `EXEC CICS LINK`, `XCTL` or `RETURN TRANSID`. Each program reads the block through its own copybook. Nothing in CICS checks that the copybooks agree.

That makes the COMMAREA one of the hardest parts of a CICS-to-Java migration:

- The layout is spread across programs. Some read the whole block, some only the first part, some only `EIBCALEN` bytes of it.
- A pseudo-conversational program finds out whether it is on its first run by checking `EIBCALEN = 0`. The Java has to carry that length, not only the fields.
- A Java class written by hand from one copybook can disagree, by one byte, with how another program reads the same block.

## A CardDemo example

CardDemo is a sample credit card application published by AWS. Most of its screens share one 160-byte COMMAREA, `CARDDEMO-COMMAREA` in [`app/cpy/COCOM01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cpy/COCOM01Y.cpy) (commit 59cc6c2). The sign-on program [`app/cbl/COSGN00C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cbl/COSGN00C.cbl) declares the incoming block as a variable-length table and tests its length:

```cobol
LINKAGE SECTION.
01  DFHCOMMAREA.
  05  LK-COMMAREA                           PIC X(01)
      OCCURS 1 TO 32767 TIMES DEPENDING ON EIBCALEN.
...
    IF EIBCALEN = 0
...
    EXEC CICS RETURN
              TRANSID (WS-TRANID)
              COMMAREA (CARDDEMO-COMMAREA)
              LENGTH(LENGTH OF CARDDEMO-COMMAREA)
    END-EXEC.
```

After a good sign-on it passes the same COMMAREA on with `EXEC CICS XCTL`, to `COADM01C` for an admin user or `COMEN01C` for anyone else.

## The commands

```bash
# 1. Scan: records the COMMAREAs, the copybooks behind them, and every LINK / XCTL / RETURN
gitgalaxy cobol refractor /path/to/carddemo --scan

# 2. Generate the Spring Boot project: one DTO per COMMAREA layout
gitgalaxy cobol to-java carddemo_gitgalaxy_clean_<TIMESTAMP>

# 3. Translate a CICS program with the rule-based translator (no model)
python -m gitgalaxy.tools.cobol_to_java.port_runner run carddemo_gitgalaxy_java_spring_<TIMESTAMP> \
    --ticket COSGN00C --backend det --source-root /path/to/carddemo --style structured --typed
```

## What the output looks like

**A data transfer object (DTO) generated from the copybook, with its readers cited.** Step 2 writes `dto/contract/CarddemoCommarea.java`. Its header lists which bytes each program reads and the line it reads them at, so a disagreement between programs shows up in review:

```java
/**
 * COBOL record CARDDEMO-COMMAREA (app/cpy/COCOM01Y.cpy), 160 bytes, from GitGalaxy's verified skeleton.
 * Bytes 0-159 of the COMMAREA Coactupc reads: MOVE DFHCOMMAREA(1:LENGTH OF CARDDEMO-COMMAREA) at app/cbl/COACTUPC.cbl:888.
 * Bytes 0-159 of the COMMAREA Coadm01c reads: MOVE DFHCOMMAREA(1:EIBCALEN) at app/cbl/COADM01C.cbl:90.
 * The COMMAREA Cosgn00c receives, as passed by RETURN TRANSID at app/cbl/COSGN00C.cbl:98.
 * ...
 */
@Data
@NoArgsConstructor
public class CarddemoCommarea {

    // CDEMO-FROM-TRANID: PIC X(04), offset 0, 4 bytes (app/cpy/COCOM01Y.cpy)
    private String cdemoFromTranid;

    // CDEMO-FROM-PROGRAM: PIC X(08), offset 4, 8 bytes (app/cpy/COCOM01Y.cpy)
    private String cdemoFromProgram;
    ...
```

Every field keeps its PICTURE, offset and length as a comment. The generator is [`cobol_to_java_transaction_forge.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/cobol_to_java_transaction_forge.py).

**The translated program binds the DTO to the COMMAREA's bytes.** In the port of COSGN00C, the task's COMMAREA is bound to the DTO's 160 bytes, and `EIBCALEN` is set from the length the caller passed:

```java
CommareaBinding ca = CommareaBinding.of(task, s_DFHCOMMAREA, CS)
        .typed(CarddemoCommarea.class, 160, (dto, area) -> in_CarddemoCommarea(dto, area, 0), (dto, area) -> fill_CarddemoCommarea(dto, area, 0))
...
Cobol.store(eibcalen, BigDecimal.valueOf(ca.calen()), false, CS);
```

`RETURN TRANSID` hands the next task both the DTO and its raw bytes:

```java
// EXEC CICS RETURN TRANSID (WS-TRANID) COMMAREA (CARDDEMO-COMMAREA) LENGTH(LENGTH OF CARDDEMO-COMMAREA) END-EXEC
task.returnTransid(wsTranid.strip(), out_CarddemoCommarea(carddemoCommarea.storage(), carddemoCommarea.offset()), BigDecimal.valueOf(160).intValue(), Cobol.commarea(carddemoCommarea, 160).bytes);
```

The port also gets entry points a Spring service can call: `handleTransaction(String transid, CarddemoCommarea request)` for a transaction start and `handleLink(CarddemoCommarea request)` for a `LINK`. Each has a version that also takes the raw `byte[]`, so bytes the DTO cannot decode are kept. These entry points are the translator's fixed wrappers around the task code that the proofs run.

## Evidence level

GitGalaxy reports evidence levels, not "proven". The reference we compare with (the oracle) is GnuCOBOL plus GitGalaxy's CICS model and IBM's documentation, not a real CICS region. For a CICS case the harness compares every task event in order, including each `RETURN` or `XCTL` with its COMMAREA and each `LINK` with the COMMAREA it returns. From the generated [CardDemo evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/aws-mainframe-modernization-carddemo/report.md) (main at `0cd2d311e`, 2026-12-16):

| Program | Level | Scenarios | Paragraphs | Branches (net) | Mutation testing |
|---|---|---|---|---|---|
| COSGN00C (sign-on) | L4 | 22 of 22 equal, 5 with injected faults (case `carddemo-signon`) | 6 of 6 | 17 of 17 | 395 of 1,048 mutants caught; 538 survivors not yet accounted for |
| COBIL00C (bill pay) | L4 | 35 of 35 equal, 13 with injected faults (case `carddemo-billpay`) | 16 of 16 | 46 of 46 | 86 of 126 sampled mutants caught; 2 survivors not yet accounted for |

L4 means equal on every scenario, with every live paragraph and every reachable branch run. Neither program is L5: some mutants of the port survive the tests and have not been explained yet. COSGN00C's lower catch rate means many small changes to its port would still pass its current 22 scenarios, even though those scenarios reach every branch.

Known gaps between the CICS model and a real region are in the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md). One of them matters for COMMAREAs in general, though not for CardDemo's: a `POINTER` is 8 bytes in the oracle and 4 on z/OS, so each side's COMMAREA is read by its own layout and compared field by field (entry C9).

## Related

- [CICS BMS map to Java](cics-bms-map-to-java.md)
- [COBOL to Java REST API](cobol-to-java-REST-API-generation.md)
- [API and service contracts](../05-04-api-and-service-contracts.md)
- [Ported COBOL-to-Java programs and their evidence](../05-19-proven-cobol-to-java-ports.md)
- [COBOL equivalence testing](cobol-equivalence-testing.md)
- See a scanned estate in 3D at [gitgalaxy.io](https://gitgalaxy.io/)
