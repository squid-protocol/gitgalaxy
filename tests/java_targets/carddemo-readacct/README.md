# Target: CardDemo account extract (READACCT, CBACT01C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-readacct**

A batch step that lists every account and writes three extracts: a snapshot of each account, a table of balances, and two
rows of unequal length. The Java was written from the COBOL and passed the same 17 runs as the rule-based port. The
reference side is GnuCOBOL, not z/OS.

## Layout

| file | role | runtime use |
|---|---|---|
| `accountextract/AccountExtract.java` | the run: what is written for each account, and when it stops | none |
| `accountextract/ExtractRows.java` | what an account becomes in each extract, as typed rows | none |
| `accountextract/ExtractRecords.java` | those rows as the records of their files | none |
| `accountextract/AccountListing.java` | what the listing shows of an account | none |
| `service/Cbact01cService.java` | the files and the entry points | through `batchjob` |

The rest comes from the shared package, [`carddemo-batch`](../carddemo-batch/README.md). The first version of this target
(2026-12-11) had its own file, record and listing classes: 353 code lines, now 157.

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-readacct --work W
python3 tests/tools/java_cleanup.py prove carddemo-readacct --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-readacct/port
```

## Source behaviour kept

- The snapshot's cycle debit is only set, to 2525.00, for an account that has none. Any other account repeats the value of
  the account before it, or leaves the column blank when there was none. The case's account 51 covers this.
- Part of the balance table is fixed test values.
- A write that answers with the end-of-file status is accepted.
- The step closes only the account file.
