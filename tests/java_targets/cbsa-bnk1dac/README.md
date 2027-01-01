# Target: CBSA display and delete account screen (BNK1DAC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **cbsa-bnk1dac**

Transaction ODAC shows the account whose number is typed (INQACC), and PF5 deletes it (DELACC).
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `cbsa-bnk1dac` | PROVED (30 scenarios through runTask; 30 through the facade, 30 entered by a facade method) |
| `cbsa-bnk1dac-generated` | PROVED (52 scenarios through runTask; 52 through the facade, 52 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `accountdisplay/AccountDisplay.java` | the rules: what may be looked up and deleted, and the messages | none |
| `accountdisplay/AccountScreen.java` | the fields of the screen | none |
| `service/Bnk1dacService.java` | keys, screen, services called, and what is kept between steps | through `bank` |

The rest comes from the shared package, [`cbsa-common`](../cbsa-common/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief cbsa-bnk1dac --work W
python3 tests/tools/java_cleanup.py prove cbsa-bnk1dac --work W \
    --shared tests/java_targets/cbsa-common/port --clean tests/java_targets/cbsa-bnk1dac/port
python3 tests/tools/java_cleanup.py prove cbsa-bnk1dac-generated --work W \
    --shared tests/java_targets/cbsa-common/port --clean tests/java_targets/cbsa-bnk1dac/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- PF5 deletes the account number that the screen sends back, not the one the program kept. What it kept only decides whether PF5
  is allowed at all.
- When the call to DELACC fails the program abends with nothing in the abend log. Every other failure is logged first.
- After an account is taken off the screen its interest rate and balances show zero, and the other fields are blank.
