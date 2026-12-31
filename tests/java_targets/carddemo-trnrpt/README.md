# Target: CardDemo transaction report (CBTRN03C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-trnrpt**

A batch step that prints the transactions of a period, with totals per page, per card and overall. The Java was
written from the COBOL and passed the same runs as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-trnrpt` | 33 (the main run and 32 runs with a file error) |

## Layout

| file | role | runtime use |
|---|---|---|
| `report/TransactionReport.java` | the rules: page breaks and totals | none |
| `report/ReportLines.java` | what each line looks like | none |
| `report/Period.java` | the first and last day | none |
| `report/ReportRun.java` | the run: reads transactions, looks up names, prints | through `batchjob` |
| `service/Cbtrn03cService.java` | the entry points | through `batchjob` |

The records and the file handling come from the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-trnrpt --work W
python3 tests/tools/java_cleanup.py prove carddemo-trnrpt --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-trnrpt/port
```

## Source behaviour kept

- The first transaction outside the period ends the report, without totals. A `NEXT SENTENCE` meant to skip it leaves the
  whole loop.
- The last transaction's amount is added a second time to the last page total, and so to the grand total.
- "Account Total" is printed when the card changes, so an account with two cards gets two. The last card gets none.
- The page check counts every line, totals and headings included. It looks for a multiple of 20 only before a transaction,
  so a page can be longer than 20 lines.
- An amount or total of zero prints as blanks.
- A read error (not "not found") on the card, type or category file does not stop the step. The line shows the account or
  name of the record read before.
