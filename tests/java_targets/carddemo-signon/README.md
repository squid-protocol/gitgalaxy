# Target: CardDemo sign-on (COSGN00C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-signon**

The sign-on screen, transaction CC00: it asks for a user ID and a password, checks them against the user file and opens
the administrator or the user menu. The Java was written from the COBOL and passed the same scenarios as the rule-based
port. The reference side is GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-signon` | 36 through `runTask`, 36 through the facade |
| `carddemo-signon-generated` | 43 and 43 |
| `carddemo-signon-linked` | 13 and 13 |

## Layout

| file | role | runtime use |
|---|---|---|
| `signon/SignOn.java` | the rules: which message, which menu, what the session keeps | none |
| `service/Cosgn00cService.java` | the CICS side: the screen, the user file, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-signon --work W
python3 tests/tools/java_cleanup.py prove carddemo-signon --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-signon/port
python3 tests/tools/java_cleanup.py prove carddemo-signon-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-signon/port
python3 tests/tools/java_cleanup.py prove carddemo-signon-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-signon/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The region's name (`ASSIGN SYSID`) has four characters and the screen field eight. The other four keep what the field
  held: LOW-VALUES when the screen was cleared, spaces when it was not.
- A user ID or a password is compared in upper case only.
- After an unknown key the cursor goes where the map puts it; every other message places it.
