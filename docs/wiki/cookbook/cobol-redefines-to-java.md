---
title: "COBOL REDEFINES to Java: One Buffer, Many Views"
description: "How to carry COBOL REDEFINES into Java so every view reads and writes the same bytes, with a CardDemo example and its equivalence evidence."
---
# COBOL REDEFINES to Java: One Buffer, Many Views

## The problem

`REDEFINES` gives the same bytes a second description. A program can write a value through one name and read it back through another, and get a different type out of the same storage. COBOL programs use it for:

- reading a binary number one byte at a time (or building one from bytes);
- splitting a timestamp or a key into parts without moving anything;
- record layouts that change with a type code, where each layout `REDEFINES` the first.

Java objects do not share memory between fields. A port that turns each view into its own field breaks as soon as the program writes one view and reads the other: the second field still holds its old value. Copying between the fields on every access is easy to get wrong and hard to test.

## A CardDemo example

CardDemo is a sample credit card application published by AWS. Its transaction posting program [`app/cbl/CBTRN02C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cbl/CBTRN02C.cbl) (commit 59cc6c2, lines 134-137) lays two characters over a two-byte binary number:

```cobol
01  TWO-BYTES-BINARY        PIC 9(4) BINARY.
01  TWO-BYTES-ALPHA         REDEFINES TWO-BYTES-BINARY.
    05  TWO-BYTES-LEFT      PIC X.
    05  TWO-BYTES-RIGHT     PIC X.
```

Paragraph `9910-DISPLAY-IO-STATUS` uses it to print a VSAM file status whose second byte is binary: it zeroes the number, moves the status byte into the right-hand character, then reads the whole thing back as a number. The same program also splits a 26-byte Db2 timestamp into year, month, day and time parts with `01 FILLER REDEFINES DB2-FORMAT-TS` (line 160).

## The commands

```bash
gitgalaxy cobol refractor /path/to/carddemo --scan
gitgalaxy cobol to-java carddemo_gitgalaxy_clean_<TIMESTAMP>
python -m gitgalaxy.tools.cobol_to_java.port_runner run carddemo_gitgalaxy_java_spring_<TIMESTAMP> \
    --ticket CBTRN02C --backend det --source-root /path/to/carddemo --style structured --typed
```

`--backend det` is the rule-based translator: it uses no model, and the same source always gives the same Java. On CardDemo it reports `CBTRN02C: deterministic port ... (attempt 1): 339/339 statements`.

## What the output looks like

The translator gives each storage area one byte buffer (`Storage`) and makes every name in it a `Field`: an offset, a length and a type over that buffer. A redefinition is just another set of fields over the same buffer. From the port of CBTRN02C:

```java
private final Storage s_TWO_BYTES_BINARY = new Storage(IMAGE_s_TWO_BYTES_BINARY.length);
...
private final Field twoBytesBinary = Field.binary(s_TWO_BYTES_BINARY, 0, 4, 0, false, false);
private final Field twoBytesRight = Field.alphanumeric(s_TWO_BYTES_BINARY, 1, 1, false);
```

The paragraph translates statement for statement, with the COBOL kept as comments:

```java
/** 9910-DISPLAY-IO-STATUS. */
private void p9910DisplayIoStatus() {
    ...
    // MOVE 0 TO TWO-BYTES-BINARY
    Cobol.move(D0, twoBytesBinary, CS);
    // MOVE IO-STAT2 TO TWO-BYTES-RIGHT
    Cobol.move(ioStat2, twoBytesRight, CS);
    // MOVE TWO-BYTES-BINARY TO IO-STATUS-0403
    Cobol.move(twoBytesBinary, ioStatus0403, CS);
```

The write to `twoBytesRight` changes byte 1 of `s_TWO_BYTES_BINARY`, so the next read of `twoBytesBinary` sees it. No copying is needed. The timestamp is the same pattern: `db2FormatTs`, `db2Yyyy` and `db2Mm` are fields at offsets 0, 0 and 5 of one 26-byte buffer.

Names that no statement uses get no field. `TWO-BYTES-LEFT` is never named in the procedure division, so the port declares only `twoBytesRight`.

**With `--typed`.** `--typed` turns WORKING-STORAGE items into plain Java fields (`long`, `String`, `BigDecimal`) only where every use allows it. When a typed item shares bytes with another view, the generator syncs the bytes before the other view is used (`typed_overlapping` in [`det/gen.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/det/gen.py)). If an item turns out to be used through its raw bytes, the translation is repeated without lifting it. In CBTRN02C both views of `TWO-BYTES-BINARY` stay byte views.

The Spring Boot skeleton from step 2 is a different layer: its JPA entities mark a REDEFINES field with a comment naming the field it overlays ([`cobol_to_java_spring_forge.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/cobol_to_java_spring_forge.py)). The shared-bytes behavior lives in the translated program, not in the entity.

## Evidence level

GitGalaxy reports evidence levels, not "proven". The reference we compare with (the oracle) is GnuCOBOL plus IBM's documentation, not z/OS. From the generated [CardDemo evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/aws-mainframe-modernization-carddemo/report.md) (main at `0cd2d311e`, 2026-12-16):

- **CBTRN02C is at L4.** Case `carddemo-posttran`: 4 scenarios and 29 runs, 28 of them with injected file faults, all equal to the COBOL; 455 of 455 output records equal.
- **Coverage:** 26 of 26 live paragraphs ran, and 95 of 96 branch outcomes. The one left over is an outcome a reviewer stated cannot be reached (the `END-OF-FILE` loop test), so the net figure is 95 of 95.
- **Mutation testing** has not been measured for this port, so it cannot be L5 yet.

L4 means the translated program matched the COBOL on every run of its case and the runs reached every live paragraph and every reachable branch. It does not mean the program behaves the same on z/OS for every possible input. Known differences between the oracle and z/OS are in the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md).

## Related

- [COBOL COMP-3 to Java BigDecimal](cobol-comp-3-to-java-bigdecimal.md)
- [CICS COMMAREA to Java](cics-commarea-to-java.md)
- [Entity and memory mapping](../05-03-entity-and-memory-mapping.md)
- [Ported COBOL-to-Java programs and their evidence](../05-19-proven-cobol-to-java-ports.md)
- [The equivalence harness](../05-20-equivalence-harness.md)
- See a scanned estate in 3D at [gitgalaxy.io](https://gitgalaxy.io/)
