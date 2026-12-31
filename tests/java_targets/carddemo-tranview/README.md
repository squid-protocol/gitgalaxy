# Target: CardDemo transaction view (COTRN01C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-tranview**

Transaction CT01 shows one transaction in full. The user types its ID, or comes from the list with one already picked.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `carddemo-tranview` | PROVED (29 scenarios through runTask; 29 through the facade, 29 entered by a facade method) |
| `carddemo-tranview-generated` | PROVED (39 scenarios through runTask; 39 through the facade, 39 entered by a facade method) |
| `carddemo-tranview-linked` | PROVED (2 scenarios through runTask; 2 through the facade, 2 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `transactionview/TransactionView.java` | the rules: what each key does, and the lookup | none |
| `service/Cotrn01cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-tranview --work W
python3 tests/tools/java_cleanup.py prove carddemo-tranview --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranview/port
python3 tests/tools/java_cleanup.py prove carddemo-tranview-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranview/port
python3 tests/tools/java_cleanup.py prove carddemo-tranview-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranview/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The transaction is read for update, although nothing is ever changed.
- A user who comes with a transaction picked from the list is sent the screen twice.
- An amount shows eight digits before the point. The record holds nine, and the first is dropped without a word.

## Left out, because the COBOL never gets there

- The sign-on screen as the place to return to when no program is named: every caller names one.
