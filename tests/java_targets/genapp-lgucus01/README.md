# Target: GenApp update customer (LGUCUS01 chain), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgucus01**

This is the Java we would like the translator to produce for GenApp's update-customer chain:

- LGUCUS01 is the front end.
- It LINKs LGUCDB01, which runs the Db2 `UPDATE CUSTOMER`.
- LGUCDB01 LINKs LGUCVS01, which rewrites the KSDSCUST record.
- Any of them LINKs LGSTSQ, the error log on the TS and TD queues.

The target is proved against the same equivalence cases as the rule-based port:

| case | scenarios | through the Spring facade |
|---|---|---|
| `genapp-lgucus01` | 6/6 | 6/6 |
| `genapp-lgucus01-generated` | 21/21 | 21/21 |
| `genapp-lgucdb01` (LGUCDB01 entered directly) | 7/7 | 7/7 |
| `genapp-lgucdb01-generated` | 22/22 | 22/22 |

The cases cover the found and missing customer, the VSAM-only customer, no COMMAREA, a wrong request id and an injected SQL fault.

The rules live in `customer/` and `errorlog/`, which use no cobolrt. Bytes appear only in `service/`, which holds the COMMAREA codec, the CICS, Db2 and VSAM adapters, and the four `@Service` entries. Each entry keeps the public contract the harness and the facade call: `runTask`, `handleLink(dto)`, `handleLink(dto, byte[])` and `lastLinkBytes()`.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `customer/CustomerDetails.java` | domain record: the nine customer fields, trailing blanks dropped | no |
| `customer/ReturnCode.java` | the outcomes the caller sees (00 / 01 / 81 / 82 / 90 / 99) | no |
| `customer/UpdateRequest.java` | the port the rules read the request and answer through | no |
| `customer/CustomerUpdateFrontEnd.java` | LGUCUS01's rules: policy count cleared, request id checked, customer service called | no |
| `customer/CustomerUpdate.java` | LGUCDB01's rules: table row, SQLCODE 100 / other, incident, file copy always updated | no |
| `customer/CustomerFileUpdate.java` | LGUCVS01's rules: read for update, rewrite, a failed step reported and raised | no |
| `errorlog/ErrorQueueEntry.java` | LGSTSQ's rules: SYSID prefix, `Q=` queue override, length arithmetic | no |
| `service/Lgucus01Service.java` | `@Service` CICS entry; LINKs LGUCDB01 | compile options only |
| `service/Lgucdb01Service.java` | `@Service` entry plus adapters: Db2 `CustomerTable` (SQLCA, `DetSql.update`), LINK LGUCVS01, incident text | yes (boundary) |
| `service/Lgucvs01Service.java` | `@Service` entry plus the KSDSCUST adapter (READ UPDATE INTO / REWRITE); a failed step abends LGV1 / LGV2 | yes (boundary) |
| `service/LgstsqService.java` | `@Service` entry; ASSIGN / RECEIVE / WRITEQ TD + TS / SEND TEXT around `ErrorQueueEntry` | yes (boundary) |
| `service/CustomerCommarea.java` | the LGCMAREA codec (32500 bytes) implementing `UpdateRequest`; the three programs' DTOs | yes (boundary) |
| `service/CommareaBinding.java` | the COMMAREA for one task: DTO, raw bytes, LINK area, exact length, handed back on return or abend. The target's own class; det now has the same shape as `cobolrt.cics.CommareaBinding` | yes (boundary) |
| `service/GenappTask.java` | one program's LINK, ABEND and RETURN, plus GenApp's shared WRITE-ERROR-MESSAGE (dated line, then `COMMAREA=` + 90 bytes) | yes (boundary) |
| `service/TaskEnded.java` | the program ended (RETURN or abend); nothing of it runs after | no |

A LINK stays a real CICS LINK, sent through the adapter. The case compares every LINK event (program, LENGTH and area bytes), and the program a LINK reaches may abend, so a LINK cannot become a plain Java call. In the domain, a LINK is a port call such as `CustomerService.update` or `CustomerFileCopy.update`, and the adapter behind the port issues the LINK.

## Against the det port

These are the same `java_likeness_score.code_markers` metrics as the INQCUST table. The det figures cover `port/service/`, the four services and their records; the target figures cover all three of its packages.

| | det port (P2) | det port (P2 + `GITGALAXY_DET_PROTO=variants,jumps`) | target |
|---|---|---|---|
| code lines | 2,387 | 2,464 | 747 (rules 142, boundary 605) |
| runtime calls / 100 lines | 29.62 | 29.46 | 14.06 (rules 0) |
| paragraph dispatch markers / 100 lines | 0.46 | 0.16 | 0 |
| methods over 60 lines | 11.4% | 10.3% | 0 |
| byte-backed field share | 0.44 | 0.42 | 0 |

The target scores 0.8 "COBOL-style names" per 100 lines. The metric is counting Java enum constants such as `FILE_READ_FAILED`; the target has no COBOL names.

The det figures were measured before #10975 moved the COMMAREA binding into `cobolrt`, and have not been re-measured.

Both det ports translate 129/129 statements and prove the case. In P2, LGUCUS01 is still a paragraph dispatcher (`int run(int)` with GO TO END-PROGRAM); the jumps proto makes it structured. Neither det port moves the rules out of the bytes.

## Prove it

1. Take a det port of the case for its `cobolrt/`:

   ```
   python3 tests/tools/det_port.py run genapp-lgucus01 --work W --style structured --typed --groups --idiomatic
   ```

2. Copy `W/genapp-lgucus01/port`.
3. Delete `service/{Lgucus01,Lgucdb01,Lgucvs01,Lgstsq}Service*` from the copy.
4. Lay these files over the copy.
5. Run:

   ```
   python3 tests/tools/equivalence.py run genapp-lgucus01 --port <that dir>
   python3 tests/tools/equivalence.py run genapp-lgucus01-generated --port <that dir>
   python3 tests/tools/equivalence.py run genapp-lgucdb01 --port <that dir>
   ```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and have the Db2 container up.

## What the translator would need to produce this

Each piece of the target is mapped to the det stage that would make it. "Existing" means the det port already makes it; "in flight" means a proto branch or open issue is working on it.

| piece of the target | det stage | status |
|---|---|---|
| `@Service` entries with `runTask` / `handleLink` / `lastLinkBytes` and the compile-option swap | entry emission | existing (same contract, same code) |
| COMMAREA bind: DTO / raw / LINK area / exact length / hand back on return and abend (`CommareaBinding`) | det emits one `cobolrt.cics.CommareaBinding` chain in each `runTask` that has a DFHCOMMAREA | existing (#10975): the binding logic is in the runtime, written once |
| LGCMAREA codec typed at the boundary (`CustomerCommarea`: header + customer view of REQUEST-SPECIFIC) | #10822 boundary decode | in flight. It needs to pick the REDEFINES view a program actually uses; LGUCDB01 uses only the customer view. |
| Structured control flow (no paragraph dispatcher in LGUCUS01) | `jumps` proto | in flight (dispatch 0.46 → 0.16 here; LGUCUS01 is structured) |
| Domain records from the COMMAREA fields (`CustomerDetails`, `UpdateRequest`) | variants / boundary decode give typed fields; lifting them into a record a rule reads | needs design: which fields form one record, named from the copybook group (`CA-CUSTOMER-REQUEST`) |
| Return codes as an enum (`ReturnCode`) | literal moves to one 9(2) field, gathered across the chain | needs design (mechanical once the field is known as a status: every `MOVE 'nn' TO CA-RETURN-CODE`) |
| Rules separated from I/O behind ports (`CustomerTable`, `CustomerFile`, `CustomerService`, `Incidents`) | the slicer: statements that only read and write domain fields vs EXEC CICS / EXEC SQL / LINK | needs design. This is the biggest piece; each EXEC becomes a port method, and the adapter keeps the exact command. |
| LINK as a port call whose adapter still LINKs | LINK emission | existing (the adapter's LINK is the det LINK); the port wrapper needs design |
| Db2 UPDATE adapter (SQLCA, host-variable widths, S9(9) COMP key truncation) | SQL stage | existing (the adapter's lines are the det's `DetSql.update` call); the domain side only sees `int sqlcode` |
| VSAM adapter (READ UPDATE INTO with LENGERR, REWRITE, store wiring) | file stage | existing (copied); moving it behind `CustomerFile` is the slicer's job |
| Abend on a failed step as a domain exception mapped to an ABEND code (`Failed` → LGV1 / LGV2) | slicer + abend emission | needs design (the pattern is `EXEC CICS ABEND` after a rule-chosen RC) |
| The shared GenApp WRITE-ERROR-MESSAGE (three programs, one shape) | cross-program dedupe | needs judgement: it is the same paragraph copied three times in the source, differing only in program name and detail text. Recognising "same paragraph, different literals" across programs is a heuristic. |
| The LGSTSQ entry rules (`ErrorQueueEntry`: `Q=` override, the length arithmetic) | slicer over WORKING-STORAGE string moves | needs design; the length arithmetic (`len - 7`, `len + 5`) must stay byte-exact |
| ABSTIME kept in `S9(8) COMP` (an incident's date is always 01011900) | numeric truncation | existing in det; in the target it is an explicit comment. Whether a Java-native log should "fix" it needs judgement (owner ruling), since the proof requires the IBM behaviour. |
| Naming (`CustomerUpdate`, `firstName`, `NOT_IN_DATABASE`) | naming from copybook names + comments | needs judgement (the det port's idiomatic names get most of the way for fields; the class and enum names are a human's) |

## Surprises

- **Every incident is dated January 1900.** GenApp keeps ABSTIME in `PIC S9(8) COMP`, so under TRUNC(STD) only the last eight digits survive. FORMATTIME of that value is 01011900. The first proof run failed on exactly this. The det port gets it right without trying, because it truncates every binary MOVE; the hand-written target had to do it on purpose (`GenappTask.reportIncident`).
- **LGUCDB01's no-COMMAREA message is overwritten.** It writes " NO COMMAREA RECEIVED" into a 47-byte variable, then `MOVE SQLCODE TO EM-SQLRC` overwrites the variable's last six bytes with `+00000`.
- **LGSTSQ's generated contract DTO mapped `caData` at offset 9, but LGSTSQ reads COMMA-DATA from offset 0.** The generator took the callers' 99-byte CA-ERROR-MSG (a 9-byte `'COMMAREA='` FILLER, then CA-DATA) as LGSTSQ's COMMAREA. The case passed anyway, because a LINK also carries the raw bytes. PR #10924 fixed the generator: the DTO is now LGSTSQ's own 90-byte DFHCOMMAREA (`commaData` at offset 0), and this target uses it (`LgstsqService`'s binding, `GenappTask.logLink`).
- **LINKs cannot become Java calls under this case contract.** The case compares every LINK event, so "LINK as a plain service call" (the INQCUST-style ideal) is a port whose adapter still issues the LINK.
