# Target: CBSA delete account (DELACC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **cbsa-delacc**

Deletes an account from the Db2 table ACCOUNT and adds a row to PROCTRAN, the list of transactions.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `cbsa-delacc` | PROVED (14 scenarios through runTask; 14 through the facade, 14 entered by a facade method) |
| `cbsa-delacc-generated` | PROVED (40 scenarios through runTask; 40 through the facade, 40 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `accountdeletion/AccountDeletion.java` | the rules: find, delete, record | none |
| `service/DelaccService.java` | the SQL statements, the COMMAREA and the entry points | boundary |

The rest comes from the shared package, [`cbsa-common`](../cbsa-common/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief cbsa-delacc --work W
python3 tests/tools/java_cleanup.py prove cbsa-delacc --work W \
    --shared tests/java_targets/cbsa-common/port --clean tests/java_targets/cbsa-delacc/port
python3 tests/tools/java_cleanup.py prove cbsa-delacc-generated --work W \
    --shared tests/java_targets/cbsa-common/port --clean tests/java_targets/cbsa-delacc/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The reply shows the account as soon as it has been read, also when the deletion then fails.
- When the transaction cannot be stored the program abends with HWPT, which undoes the deletion.
- A customer number that is no number becomes zeros, in the reply and in the transaction.
- The reply has no room for a sign on the interest rate or the overdraft, and only eight digits for the overdraft.
- The abend log shows the time as hours, minutes, minutes.

The SQL calls are in the service, not in a class of their own: the harness looks for them in the service's file, and does not judge a
fault in a statement it cannot find there.
