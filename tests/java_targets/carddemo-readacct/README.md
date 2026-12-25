# Target: CardDemo READACCT (CBACT01C), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-readacct**

The Java we would like the translator to produce for the batch job READACCT, step STEP05: CBACT01C reads the account
master (a KSDS) in key order, lists each account on SYSOUT and writes three extracts. It is proved against the same
equivalence case as the rule-based port (`tests/equivalence/carddemo-readacct`). The case has a main run (51
accounts: OUTFILE 51/51, ARRYFILE 51/51, VBRCFILE 102/102 records, SYSOUT 767/767 lines) and 15 fault runs (OPEN,
READ, WRITE and CLOSE statuses injected, each ending in the same ABEND U0999 or RETURN-CODE 0). It passed all 16
runs on the first proof run. The fault runs' SYSOUT is also byte-identical to GnuCOBOL's; the only extra lines
are libcob's own "implicit CLOSE" warnings.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | runtime use |
|---|---|---|
| `account/Account.java` | the account master record as a Java record (long id, exact decimals, date text) | none |
| `account/AccountExtract.java` | the job's rules: what each account becomes in the three extracts (rows as records) | none |
| `account/ReissueDate.java` | COBDATFT (the assembler date routine) as plain Java: `YYYY-MM-DD` to `YYYYMMDD` | none |
| `service/Cbact01cService.java` | the `@Service` step: `runBatch(dds, parm)` (same contract as the det port) | `CobolAbend` |
| `service/ReadacctFiles.java` | the files: master read in VSAM key order, the three extracts, each I/O once through `CobolFiles` | boundary |
| `service/ReadacctRecords.java` | record layouts: master in, OUTFILE / ARRYFILE / VBRCFILE records out (zoned, COMP-3) | boundary (`CobolRecords`) |
| `service/ReadacctListing.java` | SYSOUT: the per-account block, the rows, the record, the FILE STATUS line | boundary (`Sysout`) |

No `cobolrt` at all: the record codecs use the project's entity codec helpers (`entity.vsam.CobolRecords`), and no
arithmetic needs the TRUNC / NUMPROC switches.

## Against the det port (P2, `GITGALAXY_DET_PROTO=variants,jumps`, proto/java-like-skips)

Measured with `code_markers` in `tests/tools/java_likeness_score.py`, the same code as the INQCUST table. The det side is
the port's `service/Cbact01cService*.java`; the target side is all seven files.

| | det port | target |
|---|---|---|
| code lines | 747 | 353 (domain 69, step and boundary 284) |
| runtime calls / 100 lines (the metric's `Cobol.`/`Field.`/... pattern) | 39.09 | 0 |
| record-codec + SYSOUT helper calls / 100 lines (`CobolRecords.`, `Sysout.`; not in the metric) | 4.1 | 13.0 (all in `service/`) |
| paragraph dispatch markers / 100 lines | 0 | 0 |
| byte-backed field share | 60.7% | 0% |
| methods / median lines | 46 / 8 | 42 / 3.5 |
| methods over 60 lines | 0% | 0% |

Two notes on the metric:
- **It flatters the target.** Its runtime-call pattern counts neither `CobolRecords` / `Sysout` nor instance calls
  such as `files.write(...)`. The second row gives the codec and SYSOUT calls the pattern misses; the domain package
  has none of either kind.
- **Its "COBOL-style names" marker misfires on Java constants.** It reports 1.7 per 100 lines for the target, and
  every hit is an `UPPER_SNAKE` constant (`NO_DEBIT_PLACEHOLDER`, `STATUS_ROW_LENGTH`).

Unlike INQCUST, the det port has no dispatcher here: CBACT01C has no GO TO. The whole gap is data and idioms.

## Kept on purpose: a defect of the source

`1300-POPUL-ACCT-RECORD` sets `OUT-ACCT-CURR-CYC-DEBIT` only when the account's cycle debit is zero (to 2525.00).
For any other account the field keeps the previous record's value, and is blank before the first. The case's
account 51 exercises this. `AccountExtract` makes the carried value explicit (`snapshotDebit`, documented) instead
of hiding it in a reused record buffer.

The proof judges it, and the table (checked 2026-12-22 on edited copies of `port/`): without the carried value the run
is NOT PROVED at OUTFILE record 51 (COBOL `2525.00`, Java blank), and with four balance slots instead of five at
ARRYFILE record 1.

## What the translator would need to produce this

Each piece of the target, mapped to the det stage that produces it, or could:

| target piece | det stage | status |
|---|---|---|
| `@Service` step with constructor injection, `runBatch(dds, parm)`, Spring Batch job config | det port + `ReadacctJobConfig` | **exists** |
| SYSOUT lines (`Sysout.display` of values) | det DISPLAY; typed operands follow from typed fields | **exists** once fields are typed |
| `Account` as a typed record decoded at READ INTO | #10822 boundary decode (owner ruling 12-11) + #10837 `RecordCodec<T>` | **in flight** |
| no byte-backed fields at all (60.7% today) | #10822 part 2 + REDEFINES variants (the program's `TWO-BYTES-ALPHA` / `WS-REISSUE-DATE` overlays) | **in flight** |
| record codecs per FD (`ReadacctRecords`) | the generated entity `fromRecord` / `toRecord`, extended to sequential FD records | **exists for VSAM; small design for sequential** |
| file port over byte[] records (`ReadacctFiles`) instead of `DetFiles` over a storage area | follows once FD records are typed (write = encode a record) | **needs design (small)** |
| populate-then-WRITE paragraphs (1300 + 1350, 1400 + 1450, 1500 + 1550/1575) as "build a row record, write it" | a new stage: a paragraph that only MOVEs into one FD record, followed by its WRITE, becomes a record constructor | **no det stage**; the cleanup pass does it ([brief](../../../docs/java_like/cleanup_brief.md), #10908) |
| the carried cycle debit as explicit state | data flow: an FD field not set on every path before WRITE keeps its last value | **no det stage**; cleanup pass, same rule set |
| ARRYFILE's `OCCURS 5` table as `List<BalanceSlot>`, INITIALIZE as `EMPTY` | OCCURS groups as lists of records | **no det stage**; cleanup pass, same rule set |
| open / read / write / close paragraphs (`APPL-RESULT`, 88 `APPL-AOK` / `APPL-EOF`, `END-OF-FILE`, the `PERFORM UNTIL` loop) collapsed into status checks and a read loop | idiom recognition: the CardDemo file-status idiom. `APPL-AOK` is in 8 of 12 CardDemo batch programs | **needs design; pays off estate-wide** |
| `9910-DISPLAY-IO-STATUS` (the `TWO-BYTES-BINARY` REDEFINES trick) as one formatting method | the same idiom library: the paragraph is copied into 6 CardDemo programs | **needs design once; then mechanical** |
| COBDATFT (`CALL` to an assembler routine) as plain Java | a library of known routines: hand-port each routine once, then substitute every call site | **needs judgement once per routine** |
| single-use paragraphs inlined into their caller | structured style already makes them methods; inlining is a small pass | **needs design (small)** |
| names: `account` package, `AccountExtract`, `Snapshot`, `currentBalance`, `NO_DEBIT_PLACEHOLDER` | COBOL names map mechanically (`acctCurrBal`); domain names need a person or a model | **needs judgement** |

**Summary:**
- Getting from the det port to this target is mostly mechanical: about half of it is already in flight, and the
  rest is a handful of new stages.
- Only naming and the assembler routine need judgement.
- The two biggest idiom stages (the file-status pattern and the I/O-status paragraph) recur across CardDemo's batch
  programs, so they compound.

## Prove it

1. Take a det port of the case (for its `cobolrt/` and the project's other files):
   `python3 tests/tools/det_port.py run carddemo-readacct --work W --style structured --typed --groups --idiomatic`.
2. Copy `W/carddemo-readacct/port` and drop `service/Cbact01cService*` from the copy.
3. Lay `port/` from here over the copy, then run:

```
python3 tests/tools/equivalence.py run carddemo-readacct --port <that dir>
```

with `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` set to the corpora directory.
