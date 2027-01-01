# Target: CardDemo account update (COACTUPC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-acctupdate**

The account update screen, transaction CAUP: it finds an account and its customer, checks about 40 fields, asks for PF5
and saves both records. It does not save when someone else has changed one of them in the meantime. The Java was written
from the COBOL and passed the same scenarios as the rule-based port. The reference side is GnuCOBOL with a CICS stub,
not z/OS.

What `prove` printed for the case:

```
carddemo-acctupdate: PROVED (529 scenarios through runTask; 529 through the facade, 529 entered by a facade method)
```

## Layout

| file | role | runtime use |
|---|---|---|
| `accountupdate/AccountUpdate.java` | the turn: which key means what, find, check, confirm, save, and what the screen shows | none |
| `accountupdate/AccountLookup.java`, `AccountSaver.java` | reads an account and its customer; saves them | none |
| `accountupdate/ChangeChecks.java` | the rules for the fields, in the order they complain | none |
| `accountupdate/FieldChecks.java`, `DateChecks.java`, `DateVerdict.java` | one check per kind of field; dates | none |
| `accountupdate/UsCodes.java` | area codes, states and their zip codes | none |
| `accountupdate/Findings.java` | what a turn finds wrong, and its message | none |
| `accountupdate/FormField.java`, `TypedScreen.java`, `Page.java` | the fields of the screen; what was typed; what is shown | none |
| `accountupdate/Details.java`, `AccountDetails.java`, `CustomerDetails.java`, `DateText.java` | an account and its customer as the screen holds them | none |
| `accountupdate/Stage.java`, `UpdateState.java` | how far an update has come; what is remembered between two turns | none |
| `service/CoactupcService.java` | the CICS side: the screen, the files, the date service, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md). Through it, `EnteredNumber`
reads typed numbers with the runtime's NUMVAL and NUMVAL-C.

## Size

Measured with `java_likeness_score.code_markers`. The rule-based port is `CoactupcService` with its companion classes;
the first target is the one this folder held before it moved onto the shared package. The shared package is not counted.

| | rule-based port | first target | this target |
|---|---|---|---|
| code lines | 7,216 | 1,630 | 1,181 |
| byte-backed field share | 56% | 0% | 0% |
| methods | 204 | 98 | 142 |
| method lines, 90th percentile | 18 | 25 | 12 |
| methods over 60 lines | 5% | 1% | 0% |

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-acctupdate --work W
python3 tests/tools/java_cleanup.py prove carddemo-acctupdate --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-acctupdate/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.
The scenarios do not take every branch, so a rule none of them reaches is read from the source and not proved.

## Source behaviour kept

- Saving an account loses its group: the new record has no zip code, so the group is written where the zip code belongs.
- A record that is not found does not stop the search, because the test for it looks for a message that is never set.
  When the account is missing, its customer is still read, and the screen shows zeros for the account.
- When the customer cannot be locked for saving, the update is reported as saved, though nothing was written. The same
  happens when the account cannot be locked and a message is already on the screen.
- When someone else has changed a record, the screen shows the old details again, not the new ones.
- The number typed now, not the account shown before, decides whether details are shown.
- A date the date service refuses is complained about, but its fields are not marked.
- A month needs two digits, a day does not.
- A zero in a yes/no field counts as nothing typed.
- A zip code that starts with 0 always fails the check against its state: the table leaves that 0 out (`MA21` for 021).
- A label holds 25 characters, so a message says `Current Cycle Credit Limi`.
- PF3 always sets the user type to user, for an administrator too.
- The abend routine has a default message, but it tests for LOW-VALUES in a field that holds spaces, so the message is
  never set.

One detail belongs to the reference side: GnuCOBOL gives an amount a sign when it is shown. The zeros of an account that
is not found are remembered with a sign when they were shown (`00000000000{`), and without one when they were not.

Left out because it can never run: two branches of the decision after the checks (details shown and changed, and a
finished update), the test for a user who comes from the menu before the session is loaded, and the checks for letters
and digits together.

## Stage map

| piece of the target | what would produce it | state |
|---|---|---|
| `Terminal` interface with one method per command | `ports` stage (#10906) | promoted |
| straight control flow for the 51 `GO TO` exits | `jumps` (default of `structured`, #10901) | promoted |
| `AccountDetails`, `CustomerDetails` instead of COMMAREA byte storage | typed records from `typed` / `groups`, extended to the COMMAREA | open |
| one check per kind of field, called with the field and its label | folding of the `12xx` EDIT paragraphs and their COPY REPLACING attribute blocks | open |
| a page of values, marks and a cursor over one enum of fields | BMS map record with per-field attributes | open |
| rules split from the screen and the files; domain names | the LLM cleanup pass over the proven port | not a det rule |
