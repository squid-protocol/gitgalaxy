# Target: CardDemo user delete (COUSR03C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-userdel**

The screen that deletes a user, transaction CU03: ENTER looks the user up, PF5 deletes, PF3 goes back.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-userdel` | 40 through `runTask`, 40 through the facade |
| `carddemo-userdel-generated` | 36 through `runTask`, 36 through the facade |
| `carddemo-userdel-linked` | 1 through `runTask`, 1 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `userdelete/UserDelete.java` | the rules of the delete | none |
| `online/UserEditor.java` | shared: the lookup, the keys and the messages of the update and delete screens | none |
| `online/UserScreen.java` | shared: the fields of one user and the user file, for the add, update and delete screens | through `online` |
| `service/Cousr03cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-userdel --work W
python3 tests/tools/java_cleanup.py prove carddemo-userdel --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userdel/port
python3 tests/tools/java_cleanup.py prove carddemo-userdel-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userdel/port
python3 tests/tools/java_cleanup.py prove carddemo-userdel-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userdel/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- A delete that fails says "Unable to Update User...".
- A user that cannot be read is still deleted. The file refuses that, so "User ID NOT found..." is followed by
  "Unable to Update User...".
- PF5 deletes the ID on the screen, whether or not that user was looked up first.
- A lookup shows the screen twice: first the message with empty fields, then the user. A user picked from the list is
  looked up on entry, and the screen is then sent once more.
- After an unknown key the cursor goes where the map puts it.
