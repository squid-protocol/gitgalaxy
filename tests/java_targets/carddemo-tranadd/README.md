# Target: CardDemo add a transaction (COTRN02C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-tranadd**

Transaction CT02 adds a transaction. The user types an account or a card and the details, or copies the details of the
last transaction with PF5, and confirms with a Y.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `carddemo-tranadd` | PROVED (80 scenarios through runTask; 80 through the facade, 80 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `transactionentry/TransactionEntry.java` | the rules: the checks in their order, the copy, and the new record | none |
| `transactionentry/TransactionForm.java` | the details as they stand on the screen | none |
| `online/LastTransaction.java` | shared: the transaction with the highest ID | through `online` |
| `online/Rejection.java` | shared: a message and the field it is about, which ends the turn | none |
| `service/Cotrn02cService.java` | the CICS side, the call to the date check, and the entry points | through `online`; `CsutldtcService` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-tranadd --work W
python3 tests/tools/java_cleanup.py prove carddemo-tranadd --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranadd/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- When both an account and a card are typed, the account counts, and its card replaces the one typed.
- N gets the same answer as an empty field: the program asks again.
- A date the date check calls out of range (message 2513, before October 1582) is accepted.
- The new ID is the highest one plus 1. Nothing keeps two users from getting the same one; the second is told that it
  exists already.
- The new transaction takes over the unused last 20 bytes of the transaction before it.

## Left out, because the COBOL never gets there

- The sign-on screen as the place to return to when no program is named: every caller names one.
- Writing the account, the card number and the amount back to the screen as numbers changes nothing, because they were
  checked first; only the amount `-00000000.00` becomes `+00000000.00`, and that is kept.
- Everything after a screen has been sent: the program returns to CICS there.
