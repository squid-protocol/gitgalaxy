# Targets: GenApp's menu transactions (LGTESTC1, LGTESTP1-P4), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgtestp1**

The five terminal transactions that front GenApp. Each one is a BMS menu: the first task sends the empty map; the
next receives it, picks a chain of LINKed programs by the option typed, shows a result or an error, and returns under
its own transaction id. They have one shape, so one page covers all five.

| case | transaction | subject | options |
|---|---|---|---|
| `genapp-lgtestc1` | `SSC1` | customer | inquire, add, update |
| `genapp-lgtestp1` | `SSP1` | motor policy | inquire, add, delete, update |
| `genapp-lgtestp2` | `SSP2` | endowment (life) policy | inquire, add, delete, update |
| `genapp-lgtestp3` | `SSP3` | house policy | inquire, add, delete, update |
| `genapp-lgtestp4` | `SSP4` | commercial policy | inquire (by one of four keys), add, delete |

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

One folder per case, one file in each: `genapp-<program>/port/service/<Program>Service.java`.

| piece | role | uses cobolrt? |
|---|---|---|
| `@Service <Program>Service` | the det service's public entry | yes (boundary) |
| nested menu class (`MotorPolicyMenu`, `CustomerMenu`, ...) | the rules: options, what goes on the screen and in the COMMAREA, rollback | no |
| `Screen`, `Item` | the map's named fields | no |
| `CommArea`, `Ca` | the COMMAREA items the menu reads or writes, as bytes | no |
| interfaces `Terminal`, `Programs`, `Numbers` (and LGTESTC1's `ControlQueue`) | ports around `EXEC CICS` and the COBOL number moves | no |
| inner class `Cics` | the ports on `CicsTask` | yes (boundary) |

The five classes repeat their boundary code. A target folder holds one case's Java, so nothing is shared between them.

## Proof

Through the #10922 loop. The run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgtestc1` | PROVED, 18/18 and 18/18 |
| `genapp-lgtestp1` | PROVED, 25/25 and 25/25 |
| `genapp-lgtestp2` | PROVED, 25/25 and 25/25 |
| `genapp-lgtestp3` | PROVED, 25/25 and 25/25 |
| `genapp-lgtestp4` | PROVED, 25/25 and 25/25; the oracle refuses one fault run (below) |

LGTESTP4's run `add--sql-lgapdb01-316` is not judged: the oracle reports `GGSQL: statement not modelled: the CLI
failed it in the client (no Db2 SQLCODE)`.

Negative controls, each an edited copy of a target:

| case | edit | result |
|---|---|---|
| `genapp-lgtestp1` | a changed screen field | not proved (the field) |
| `genapp-lgtestp1` | a changed LINK COMMAREA | not proved (the area) |
| `genapp-lgtestp1` | no SYNCPOINT ROLLBACK | not proved |
| `genapp-lgtestp1` | another RETURN TRANSID | not proved |
| `genapp-lgtestp1` | another SEND TEXT | not proved |
| `genapp-lgtestp1` | the delete screen sent once, not twice | not proved |
| `genapp-lgtestp4` | `03ICOM` where `02ICOM` belongs | not proved (the area) |
| `genapp-lgtestp4` | no SYNCPOINT ROLLBACK | not proved |
| `genapp-lgtestc1` | another queue record rewritten | not proved |
| `genapp-lgtestc1` | a queue record written one byte shorter | not proved |
| `genapp-lgtestc1` | no SYNCPOINT ROLLBACK | not proved |
| `genapp-lgtestc1` | no ENQ | **still proved** |

**LGTESTC1's ENQ and DEQ are not proved.** The last control shows that dropping the ENQ changes no compared event.
The resource name is read from the source.

## Against the det port

`java_likeness_score.code_markers`, each case's det service (and LGTESTC1's record class) against the target; the
five cases summed:

| marker | det port | target |
|---|---|---|
| code lines | 8132 | 2747 |
| methods | 301 | 286 |
| median method lines | 9 | 5 |
| 90th-percentile method lines | 52 | 17 |
| runtime calls per 100 lines | 55.4 | 9.7 |

## Kept from the source

- CLEAR redraws the empty map with MAPONLY. PF3 and MAPFAIL send `Transaction ended` and end the task.
- The symbolic map's input and output halves share storage: what a RECEIVE leaves is what the next SEND carries.
- Update shows the record, receives the screen a second time in the same task, then sends the changes. A failed
  update is not rolled back; a failed add or delete is.
- LGTESTP1 sends the screen twice after a delete.
- **Source defect, kept:** when an add fails, LGTESTP2 and LGTESTP3 move the message to `ERP1FLDO`, a field of the
  motor map, so their own screen does not show it.
- LGTESTC1 turns `x'00'` in the returned names into `x'40'`, the EBCDIC space (the det port writes the same byte).
- LGTESTC1's three `GENACNTL` items are longer than their `FROM` values and are written padded with spaces, as the
  oracle does (register X6, assumed).

## Stage map

| piece | stage |
|---|---|
| ports around each `EXEC CICS`, rules in a class with none | separate rules from I/O |
| the symbolic map as one screen record with named fields | BMS map as a typed record |
| `HANDLE AID` / `HANDLE CONDITION` as the result of `receive` | structured control flow from handlers |
| the error paragraphs (`NO-ADD`, `NO-DATA`, `ERROR-OUT`) as one `fail` method | fold `GO TO` exits into a method with the message as argument |
| one paragraph of `MOVE`s per direction (`readPolicy`, `showPolicy`) | extract an `EVALUATE` arm into named methods |
| the same menu shape in five programs | shared screen and COMMAREA types across a mapset |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgtestp1 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgtestp1 --clean tests/java_targets/genapp-lgtestp1/port --work W
```

The same two commands, with the other case's name and folder, prove the rest. Set `JAVA_HOME` to a JDK 17 and
`GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
