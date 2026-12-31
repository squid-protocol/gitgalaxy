---
title: "COBOL COMP-3 to Java BigDecimal"
description: "Convert COBOL COMP-3 packed decimal fields to Java BigDecimal with the same digits, scale, sign and truncation, shown on real CardDemo programs."
---
# COBOL COMP-3 to Java BigDecimal

## The problem

`COMP-3` (packed decimal) stores two decimal digits per byte, with the sign in the last half-byte. `PIC S9(10)V99 COMP-3` holds 12 digits in 7 bytes. The decimal point is not stored at all: the `V` in the PICTURE says where it goes.

Java has no type that behaves like this. Three things go wrong when the conversion is written by hand or guessed by a model:

- **`double` loses cents.** 0.10 has no exact binary form. Money has to be `BigDecimal` with the PICTURE's scale.
- **The sign half-byte has several valid values.** `C` and `F` mean positive, `D` means negative, and `A`, `B` and `E` are also legal. A decoder that only checks for `D` can misread a sign. One that turns bad bytes into zero hides a data error that would stop the job (S0C7) on the mainframe.
- **Storing back truncates.** `ADD 1 TO WS-LINE-COUNTER` on a `PIC 9(09) COMP-3` field keeps 9 digits and drops any sign. A plain `BigDecimal.add` keeps growing and keeps the sign.

## A CardDemo example

CardDemo is a sample credit card application published by AWS. Its account reader [`app/cbl/CBACT01C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cbl/CBACT01C.cbl) (commit 59cc6c2, line 67) writes a packed field into its output record:

```cobol
05  OUT-ACCT-CURR-CYC-DEBIT    PIC S9(10)V99
                               USAGE IS COMP-3.
```

The transaction report [`app/cbl/CBTRN03C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cbl/CBTRN03C.cbl) (line 129) keeps packed counters in WORKING-STORAGE:

```cobol
05 WS-LINE-COUNTER    PIC 9(09) COMP-3
                                 VALUE 0.
05 WS-PAGE-SIZE       PIC 9(03) COMP-3
                                 VALUE 20.
```

## The commands

```bash
# 1. Scan the estate and stage the verified facts (copybooks, record layouts, PICTUREs)
gitgalaxy cobol refractor /path/to/carddemo --scan

# 2. Generate the Spring Boot project and one porting ticket per program
gitgalaxy cobol to-java carddemo_gitgalaxy_clean_<TIMESTAMP>

# 3. Translate one program with the rule-based translator (no model)
python -m gitgalaxy.tools.cobol_to_java.port_runner run carddemo_gitgalaxy_java_spring_<TIMESTAMP> \
    --ticket CBTRN03C --backend det --source-root /path/to/carddemo --style structured --typed
```

Step 3 prints the statement count and the path of the port, for example `CBTRN03C: deterministic port ai_agent_jobs/ports/CBTRN03C/overlay/service/Cbtrn03cService.java (attempt 1): 315/315 statements`.

## What the output looks like

The snippets below are from running those commands on CardDemo.

**A packed field inside a record stays a view over the record's bytes.** The port of CBACT01C declares the output field by its offset, digit count, scale and sign:

```java
private final Field outAcctCurrCycDebit = Field.packed(s_OUT_ACCT_REC, 90, 12, 2, true);
private final Field outAcctGroupId = Field.alphanumeric(s_OUT_ACCT_REC, 97, 10, false);
```

12 digits with 2 decimals, signed, 7 bytes: the next field starts at offset 97. The written record has the same bytes the COBOL writes, so a downstream program that reads the file still works.

**A standalone packed item becomes a `BigDecimal` field.** With `--typed`, the port of CBTRN03C lifts the counters to typed Java fields, and every store goes through the runtime so it truncates as COBOL does:

```java
private BigDecimal wsLineCounter;  // WS-LINE-COUNTER PIC 9(09) PACKED
private BigDecimal wsPageSize;  // WS-PAGE-SIZE PIC 9(03) PACKED
...
// ADD 1 TO WS-LINE-COUNTER
BigDecimal t9 = D1;
wsLineCounter = Cobol.packed(wsLineCounter.add(t9), 9, 0, false, false, CS);
```

`Cobol.packed(value, digits, scale, signed, rounded, cs)` stores the value into a scratch packed item and reads it back. That gives the high-order truncation, the scale, `ROUNDED` and the dropped sign of an unsigned item. Constants such as `MOVE 2525.00` become `new BigDecimal("2525.00")`, never a `double`.

The runtime code is in [`det/cobolrt/Field.java`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/det/cobolrt/Field.java) (`Field.packed`), [`det/cobolrt/Codec.java`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/det/cobolrt/Codec.java) (the packed codec and its sign rule) and [`det/cobolrt/Cobol.java`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/det/cobolrt/Cobol.java) (`Cobol.packed`).

**Reading packed bytes outside a translated program.** Step 2 also writes `util/EbcdicDecoderUtil.java` into the project. Its `unpackComp3(byte[] packedBytes, int scale, String field)` returns a `BigDecimal`. A digit half-byte above 9 or a sign half-byte below `A` throws `PackedDecimalDataException`, the S0C7 the mainframe would raise, instead of returning zero. The generator is [`cobol_to_java_decoder_forge.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/cobol_to_java_decoder_forge.py). To turn a whole packed file into CSV without Java, see [Unpacking ETL from CBL files](unpacking-etl-from-cbl-files.md).

## Evidence level

GitGalaxy reports evidence levels, not "proven". The reference we compare with (the oracle) is GnuCOBOL plus IBM's documentation, not z/OS. The figures below come from the generated [CardDemo evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/aws-mainframe-modernization-carddemo/report.md), rendered from main at `0cd2d311e` on 2026-12-16.

| Program | Level | Equivalence runs | Paragraphs | Branches (net of reviewed infeasible) | Mutation testing |
|---|---|---|---|---|---|
| CBACT01C | L4 | 16 runs, all equal (case `carddemo-readacct`) | 16 of 16 | 43 of 43 | 102 of 127 sampled mutants caught; 23 survivors not yet accounted for, so not L5 |
| CBTRN03C | L4 | 25 runs, 24 of them with injected faults; 447 of 447 records equal (case `carddemo-trnrpt`) | 26 of 26 | 81 of 81 | not measured |

The `carddemo-readacct` case compares the output files that hold the packed fields (`OUTFILE` and `ARRYFILE`) record by record against the COBOL's ([case file](https://github.com/squid-protocol/gitgalaxy/blob/main/tests/equivalence/carddemo-readacct/case.json)). Across the estate, 42 of CardDemo's 44 programs are at L4 or above, and the other two have source defects that IBM's compiler rejects ([progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md)).

What this does not show: the comparison runs are on Linux, not on z/OS. Every known difference between the oracle and z/OS is listed in the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md).

## Related

- [COBOL REDEFINES to Java](cobol-redefines-to-java.md)
- [EBCDIC to Java: picking the code page](ebcdic-code-page-in-java.md)
- [COBOL to Java data serialization](cobol-to-java-mainframe-data-serialization-forge.md)
- [Ported COBOL-to-Java programs and their evidence](../05-19-proven-cobol-to-java-ports.md)
- [COBOL equivalence testing](cobol-equivalence-testing.md)
- See a scanned estate in 3D at [gitgalaxy.io](https://gitgalaxy.io/)
