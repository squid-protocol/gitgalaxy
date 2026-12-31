# Target: CardDemo user add (COUSR01C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-useradd**

The screen that adds a user, transaction CU01: every field must be filled in, and the user ID must be new.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-useradd` | 29 through `runTask`, 29 through the facade |
| `carddemo-useradd-generated` | 34 through `runTask`, 34 through the facade |
| `carddemo-useradd-linked` | 1 through `runTask`, 1 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `useradd/UserAdd.java` | the rules: what must be typed, and what each answer of the file means | none |
| `online/UserScreen.java` | shared: the fields of one user and the user file, for the add, update and delete screens | through `online` |
| `service/Cousr01cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-useradd --work W
python3 tests/tools/java_cleanup.py prove carddemo-useradd --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-useradd/port
python3 tests/tools/java_cleanup.py prove carddemo-useradd-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-useradd/port
python3 tests/tools/java_cleanup.py prove carddemo-useradd-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-useradd/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The ID and password are stored as typed. The sign-on compares in upper case only, so a user added with small
  letters in either cannot sign on.
- The user type is not checked: any character is stored.
- A failed write is not logged, unlike on the update and delete screens.
- The message shows the ID up to its first space.
