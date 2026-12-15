# Target: CardDemo COACTUPC, written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-acctupdate**

The Java we would like the translator to produce for COACTUPC, a 3270 screen program: search an account, show it,
edit about 40 fields, confirm, and rewrite the account and customer records. It is proved against the same
equivalence case as the rule-based port (`tests/equivalence/carddemo-acctupdate`): 249 scenarios, and the same 249
again through the REST facade.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `account/AccountUpdate.java` | the turn: keys, fetch, what changed, confirm, write; records and the `Region` port | no |
| `account/FieldEdits.java` | the field edit rules (mandatory, yes/no, letters, amounts, phone, SSN, state, zip, dates) | no |
| `account/UpdateScreen.java` | screen values, attributes, colours, cursor, messages | no |
| `service/CoactupcService.java` | the `@Service` CICS entry, the CICS / VSAM adapter, COMMAREA, map and record codecs | yes (boundary) |

## Against the det port

Det port: `--style structured --typed --groups --idiomatic`, `CoactupcService` with its records class. Measured with
`java_likeness_score.code_markers`.

| | det port | target |
|---|---|---|
| code lines | 6,316 | 1,630 |
| runtime calls / 100 lines | 91.7 | 1.9 |
| byte-backed field share | 62% | 0% |
| paragraph dispatch markers / 100 lines | 0.016 | 0 |
| method lines, 90th percentile | 46 | 25 |
| methods over 60 lines | 8% | 1% |

## Prove it

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` set to the corpora directory:

```
python3 tests/tools/java_cleanup.py prove carddemo-acctupdate --clean tests/java_targets/carddemo-acctupdate/port --work W --first-difference
```

## What the proof does and does not say

The oracle is GnuCOBOL with our CICS stub, not z/OS. The claim is for the 249 scenarios: they do not take every
branch of the program, so rules read from the source and not reached by a scenario are unproven. The det port stays
the reference for those.

## Source behaviour kept

The target keeps these because the COBOL does them; fixing one is a decision for the program's owner.

- The "account not found" and "customer not found" tests after the reads never hold (the message they test for is
  built with STRING). The customer is read after a failed account read, and the result, or an empty record, is
  remembered.
- A field name is held in 25 characters, so a message says `Current Cycle Credit Limi`.
- The abend routine's default message tests for low-values in a field that holds spaces, so an unexpected abend is
  reported without one.
- The account typed, not the account remembered, decides whether the old and new values are shown.

One behaviour is copied from the oracle without an explanation from the source: the old balances of an unread account
are written as signed zeros (`00000000000{`), and unsigned (`000000000000`) when the customer was not read either.

## Stage map

| piece of the target | what would produce it | state |
|---|---|---|
| `Region` interface with one method per command, adapter keeping the exact command | `ports` stage (#10906) | prototype |
| straight control flow for the 51 `GO TO` exits | `jumps` (default of `structured`, #10901) | promoted |
| `Details`, `AccountData`, `CustomerData` records instead of COMMAREA byte storage | typed records from `typed` / `groups`, extended to the COMMAREA | open |
| one edit method per field shape, called with the field's name | house-idiom folding of the `12xx` EDIT paragraphs and their COPY REPLACING attribute blocks | open |
| screen attribute and colour tables as maps over an enum of fields | BMS map record with per-field attributes | open |
| rules split from screen building and from the adapter; domain names | the LLM cleanup pass over the proven port | not a det rule |

The largest gain is the second data copy that disappears: the det port moves each value through the map, the
working-storage item and the COMMAREA bytes, and the target decodes once at the boundary.
