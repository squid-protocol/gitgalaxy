# Target: CardDemo card listing (CBACT02C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-readcard**

A batch step that prints every record of the card file in key order. The Java was written from the COBOL and passed the
same runs as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-readcard` | 7 (the main run and 6 runs with a file error) |
| `carddemo-readcard-generated` | 1 |

`service/Cbact02cService.java` is the whole target: it names the file and the messages. The listing itself is
`MasterListing` in the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-readcard --work W
python3 tests/tools/java_cleanup.py prove carddemo-readcard --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-readcard/port
python3 tests/tools/java_cleanup.py prove carddemo-readcard-generated --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-readcard/port
```

## Source behaviour kept

- Any file status other than 00, or 10 at the end of the file, prints the status and ends the step with abend U0999.
