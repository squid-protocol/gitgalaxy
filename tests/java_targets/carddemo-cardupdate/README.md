# Target: CardDemo card update (COCRDUPC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-cardupdate**

The card update screen, transaction CCUP: it finds a card, checks the changes, asks for PF5 and saves them. It does not
save when someone else has changed the card in the meantime. The Java was written from the COBOL and passed the same
scenarios as the rule-based port. The reference side is GnuCOBOL with a CICS stub, not z/OS.

What `prove` printed for the case:

```
carddemo-cardupdate: PROVED (59 scenarios through runTask; 59 through the facade, 59 entered by a facade method)
```

## Layout

| file | role | runtime use |
|---|---|---|
| `cardupdate/CardUpdate.java` | the rules: find a card, check the changes, confirm, save | none |
| `cardupdate/CardEdits.java` | what each field may hold | none |
| `cardupdate/Stage.java` | how far an update has come, and its prompt | none |
| `cardupdate/Details.java` | a card as the screen holds it | none |
| `cardupdate/UpdateState.java` | what is remembered between two turns | none |
| `cardupdate/Page.java` | what the screen shows | none |
| `service/CocrdupcService.java` | the CICS side: the screen, the card file, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-cardupdate --work W
python3 tests/tools/java_cleanup.py prove carddemo-cardupdate --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-cardupdate/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- Saving a card loses its security code. The screen has no field for it, so the record is written with three spaces
  there.
- Only the card number is looked up. The account typed is not compared with the card's account, and saving writes the
  typed account into the record.
- When the card cannot be locked for saving and a message is already on the screen, the update is reported as saved.
- A card chosen in the list is marked as shown even when it was not found.
- When PF12 cannot read the card again, the old name and status stay on the screen and the expiry date is lost.
- A name of zeros counts as no name, and a month or year of zeros as none.
- The check for a user who comes from the menu reads the session before it is loaded, so it never fires. It is left
  out.
- PF3 always sets the user type to user, for an administrator too.
- The abend routine has a default message, but it tests for LOW-VALUES in a field that holds spaces, so the message is
  never set.
