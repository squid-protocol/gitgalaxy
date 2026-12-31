# Target: CardDemo card view (COCRDSLC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-cardview**

The card detail screen, transaction CCDL: it asks for an account and a card number and shows the card. The card list
also opens it with a card already chosen. The Java was written from the COBOL and passed the same scenarios as the
rule-based port. The reference side is GnuCOBOL with a CICS stub, not z/OS.

What `prove` printed for each case:

```
carddemo-cardview: PROVED (30 scenarios through runTask; 30 through the facade, 30 entered by a facade method)
carddemo-cardview-generated: PROVED (35 scenarios through runTask; 35 through the facade, 35 entered by a facade method)
```

## Layout

| file | role | runtime use |
|---|---|---|
| `cardview/CardView.java` | the rules: which card is asked for, and what the screen says | none |
| `service/CocrdslcService.java` | the CICS side: the screen, the card file, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-cardview --work W
python3 tests/tools/java_cleanup.py prove carddemo-cardview --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-cardview/port
python3 tests/tools/java_cleanup.py prove carddemo-cardview-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-cardview/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- Only the card number is looked up. The account number must be valid, but it is not compared with the card's account.
- The check for a user who comes from the menu reads the session before it is loaded, so it never fires. It is left
  out.
- PF3 always sets the user type to user, for an administrator too.
- The abend routine has a default message, but it tests for LOW-VALUES in a field that holds spaces, so the message is
  never set.
- Dead code left out: the read by account (`9150-GETCARD-BYACCT`) and `SEND-LONG-TEXT`.
