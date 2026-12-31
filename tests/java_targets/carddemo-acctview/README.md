# Target: CardDemo account view (COACTVWC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-acctview**

The account view screen, transaction CAVW: it asks for an account number, finds its customer through the cross-reference
and shows both. The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference
side is GnuCOBOL with a CICS stub, not z/OS.

What `prove` printed for each case:

```
carddemo-acctview: PROVED (44 scenarios through runTask; 44 through the facade, 44 entered by a facade method)
carddemo-acctview-generated: PROVED (63 scenarios through runTask; 63 through the facade, 63 entered by a facade method)
```

## Layout

| file | role | runtime use |
|---|---|---|
| `accountview/AccountView.java` | the rules: account, then its customer, then the messages | none |
| `service/CoactvwcService.java` | the CICS side: the screen, the three files, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-acctview --work W
python3 tests/tools/java_cleanup.py prove carddemo-acctview --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-acctview/port
python3 tests/tools/java_cleanup.py prove carddemo-acctview-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-acctview/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The customer is read and shown even when the account could not be read.
- "Account number not provided" is always replaced by "No input received", and the "Displaying details" message is
  never shown.
- The card number of the cross-reference goes into the session unchecked; one with letters becomes 0.
- The not-found messages are cut off at 75 characters.
- The check for a user who comes from the menu reads the session before it is loaded, so it never fires. It is left
  out.
- PF3 always sets the user type to user, for an administrator too.
- The abend routine has a default message, but it tests for LOW-VALUES in a field that holds spaces, so the message is
  never set.
