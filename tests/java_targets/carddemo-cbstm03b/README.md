# Target: CardDemo statement files (CBSTM03B), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-cbstm03b**

The subprogram that reads files for the statement job. Its caller passes a 1040-byte block with a file name, a one-letter
operation (open, close, read the next record, read by key) and a key. It gets back the file status and the record. The
Java was written from the COBOL and passed the same calls as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | calls passed |
|---|---|
| `carddemo-cbstm03b` | 99, four of them an OPEN made to fail |

## Layout

| file | role | runtime use |
|---|---|---|
| `statementfiles/FileRequests.java` | what each request does, and the status it answers with | none |
| `statementfiles/StatementFiles.java` | the four files, also used by [`carddemo-cbstm03a`](../carddemo-cbstm03a/README.md) | none |
| `service/RequestBlock.java` | the caller's block, field by field | boundary |
| `service/Cbstm03bService.java` | the entry points a caller uses | boundary |

The rest comes from the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-cbstm03b --work W
python3 tests/tools/java_cleanup.py prove carddemo-cbstm03b --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-cbstm03b/port
```

## Source behaviour kept

- An operation the file does not have (a write, or a read by key on a file read in order) does nothing. The answer is the
  status of the file's last operation, or two spaces when there was none.
- For a file name it does not know, the block comes back unchanged: the caller gets no error.
- When nothing was read, the record in the block stays what the caller put there.
- The customer key is text and the account key a number, so a short key is padded with spaces in one and with leading
  zeros in the other.
- A file stays open between calls, and keeps its place.
