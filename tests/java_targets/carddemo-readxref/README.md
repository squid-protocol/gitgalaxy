# Target: CardDemo card cross-reference listing (CBACT03C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-readxref**

A batch step that prints every record of the card cross-reference file in key order. The Java was written from the COBOL and passed the
same runs as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-readxref` | 7 (the main run and 6 runs with a file error) |
| `carddemo-readxref-generated` | 1 |

`service/Cbact03cService.java` is the whole target: it names the file and the messages. The listing itself is
`MasterListing` in the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-readxref --work W
python3 tests/tools/java_cleanup.py prove carddemo-readxref --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-readxref/port
python3 tests/tools/java_cleanup.py prove carddemo-readxref-generated --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-readxref/port
```

## Source behaviour kept

- Each record is printed twice: the read paragraph prints it and so does the main loop.
- Any file status other than 00, or 10 at the end of the file, prints the status and ends the step with abend U0999.
