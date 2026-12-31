# Target: CardDemo transaction list (COTRN00C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-tranlist**

Transaction CT00 lists the transactions, ten to a page. PF7 and PF8 turn the page, and S in front of a transaction opens
it.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `carddemo-tranlist` | PROVED (40 scenarios through runTask; 40 through the facade, 40 entered by a facade method) |
| `carddemo-tranlist-linked` | PROVED (2 scenarios through runTask; 2 through the facade, 2 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `transactionlist/TransactionList.java` | the rules: which row was chosen, and what each key does | none |
| `online/Pager.java` | shared: a page forwards or backwards through a file, and its messages | none |
| `online/ListPosition.java` | shared: where the list stands, as the session keeps it | none |
| `service/Cotrn00cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-tranlist --work W
python3 tests/tools/java_cleanup.py prove carddemo-tranlist --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranlist/port
python3 tests/tools/java_cleanup.py prove carddemo-tranlist-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-tranlist/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- Every message met while reading is sent at once, and then again with the page. On entry the page is sent twice.
- Only the first row with something typed in front of it counts. Another letter than S gives a message, and the list
  starts again at page 1.
- An ID to start from has to fill its field with 16 digits. A shorter one is refused as not numeric; the browse is then
  started all the same and left open.
- Starting past the last transaction ends in an abend: the browse did not start, and ending it fails.
- A page back that meets the start of the file before it is full keeps the page number it had, and its first rows stay
  empty.
- A page that is not full leaves the first or the last ID of an earlier page in the session.
- A user who arrives with a key other than ENTER, PF3 or PF7 does not see the first transaction. PF5 on the transaction
  view does that. No case covers it.

## Left out, because the COBOL never gets there

- The sign-on screen as the place to return to when no program is named: every caller names one.
