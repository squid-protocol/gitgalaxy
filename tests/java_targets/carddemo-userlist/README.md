# Target: CardDemo user list (COUSR00C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-userlist**

The list of users, transaction CU00, ten to a page: PF7 and PF8 turn the page, and U or D in front of a user opens the
update or the delete screen.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-userlist` | 75 through `runTask`, 75 through the facade |
| `carddemo-userlist-linked` | 13 through `runTask`, 13 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `userlist/UserList.java` | the rules: which row was chosen, and what each key does | none |
| `online/Pager.java` | shared: a page forwards or backwards through a file, and its messages | none |
| `online/UserListPosition.java` | shared: where the list stands, as the session keeps it | none |
| `service/Cousr00cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-userlist --work W
python3 tests/tools/java_cleanup.py prove carddemo-userlist --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userlist/port
python3 tests/tools/java_cleanup.py prove carddemo-userlist-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-userlist/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- Every message met while reading is sent at once, and then again with the page. On entry the page is sent twice.
- Only the first row with something typed in front of it counts.
- A row chosen with another letter gives a message, and the list starts again at page 1.
- A page back that meets the start of the file before it is full keeps the page number it had, and its first rows stay
  empty.
- A page that is not full leaves the first or the last ID of an earlier page in the session.
- Starting past the last user ends in an abend: the browse did not start, and ending it fails.
- A user who arrives with a key other than ENTER, PF3 or PF7 would not see the first record.
