# Target: CardDemo daily posting (CBTRN02C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-posttran**

A batch step that posts the day's card transactions. Each one is checked against its card and account. A good one
updates the account and its category balance and goes to the transaction file; a bad one goes to the rejects with a
reason. The Java was written from the COBOL and passed the same runs as the rule-based port. The reference side is
GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-posttran` | 35 (the main run and 34 runs with a file error) |
| `carddemo-posttran-generated` | 1 |

## Layout

| file | role | runtime use |
|---|---|---|
| `posting/PostingRules.java` | the rules: when an account accepts a transaction, and what it does to the balances | none |
| `posting/Rejection.java` | the four reasons for a reject | none |
| `posting/DailyPosting.java` | the run: reads, checks, posts or rejects, counts | through `batchjob` |
| `service/Cbtrn02cService.java` | the entry points and the return code | through `batchjob` |

The records and the file handling come from the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-posttran --work W
python3 tests/tools/java_cleanup.py prove carddemo-posttran --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-posttran/port
python3 tests/tools/java_cleanup.py prove carddemo-posttran-generated --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-posttran/port
```

## Source behaviour kept

- Negative amounts, such as refunds, are summed as a negative cycle debit, which is then subtracted. So they use up the
  credit limit instead of freeing it.
- The cycle balance is worked out with nine whole digits, one less than the account holds. A higher digit is lost before
  the credit limit is compared.
- A transaction that is both over limit and too late is rejected as too late only.
- A read error (not "not found") on the card or account file does not stop the step. The program goes on with the record
  it read before, so the amount is posted to the previous account. The limit and the date are then checked only if the
  account was read.
- The result of updating the account is not looked at. The transaction is still written when the update failed. The
  reason the COBOL sets then (109) is never used, so it is left out.
- A new category balance keeps the unused last 22 bytes of the balance read before it.
- When closing the rejects file fails, the status printed is the cross-reference file's.
- The return code is 4 when anything was rejected.
