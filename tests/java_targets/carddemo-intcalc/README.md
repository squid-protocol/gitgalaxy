# Target: CardDemo interest calculation (CBACT04C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-intcalc**

A batch step that charges a month's interest. For each category balance it finds the rate of the account's group,
writes an interest transaction, and adds the account's total to its balance. The Java was written from the COBOL and
passed the same runs as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-intcalc` | 26 (the main run and 25 runs with a file error) |
| `carddemo-intcalc-generated` | 1 |

## Layout

| file | role | runtime use |
|---|---|---|
| `interest/InterestRules.java` | the rules: the interest on a balance, the charge, the start of a new cycle | none |
| `interest/DisclosureGroup.java` | the yearly rate of a group of accounts | none |
| `interest/InterestRun.java` | the run: groups balances by account, finds rates, writes charges | through `batchjob` |
| `service/Cbact04cService.java` | the entry points | through `batchjob` |

The records and the file handling come from the shared package, [`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-intcalc --work W
python3 tests/tools/java_cleanup.py prove carddemo-intcalc --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-intcalc/port
python3 tests/tools/java_cleanup.py prove carddemo-intcalc-generated --work W \
    --shared tests/java_targets/carddemo-batch/port --clean tests/java_targets/carddemo-intcalc/port
```

## Source behaviour kept

- The last account is never updated. The COBOL has the call for it, but on a path its loop cannot reach. That account's
  interest is written as transactions and is missing from its balance, and its cycle is not reset.
- Interest drops parts of a cent; it does not round.
- Sums keep nine whole digits and drop higher ones.
- A failed open of the disclosure group file is reported as the rejects file, and a failed open of the cross-reference
  file has the status added to its message.
- The fee paragraph is empty in the COBOL and is left out.
