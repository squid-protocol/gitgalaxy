# Target: CardDemo user update (COUSR02C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-userupd**

The screen that changes a user, transaction CU02: ENTER looks the user up, PF5 saves, PF3 saves and goes back.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-userupd` | 42 through `runTask`, 42 through the facade |
| `carddemo-userupd-generated` | 34 through `runTask`, 34 through the facade |
| `carddemo-userupd-linked` | 1 through `runTask`, 1 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `userupdate/UserUpdate.java` | the rules: what must be typed, and when there is something to save | none |
| `online/UserEditor.java` | shared: the lookup, the keys and the messages of the update and delete screens | none |
| `online/UserScreen.java` | shared: the fields of one user and the user file, for the add, update and delete screens | through `online` |
| `service/Cousr02cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-userupd --work W
python3 tests/tools/java_cleanup.py prove carddemo-userupd --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userupd/port
python3 tests/tools/java_cleanup.py prove carddemo-userupd-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userupd/port
python3 tests/tools/java_cleanup.py prove carddemo-userupd-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userupd/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- PF3 leaves whether or not the save worked. An error message is sent, and the next screen replaces it.
- A user that cannot be read is still written. The file refuses that, so "User ID NOT found..." is followed by
  "Unable to Update User...".
- Saving shows "Press PF5 key to save your updates ..." before the result.
- A lookup shows the screen twice: first the message with empty fields, then the user. A user picked from the list is
  looked up on entry, and the screen is then sent once more.
- The user type is not checked: any character is stored.
- After an unknown key the cursor goes where the map puts it.
