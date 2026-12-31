# Target: CardDemo main menu (COMEN01C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-menu**

The menu for ordinary users, transaction CM00: it lists eleven options and hands over to the program of the one chosen.
Option 11 belongs to a module that may be absent, so the program asks first whether it is installed.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-menu` | 20 through `runTask`, 20 through the facade; 2 more not judged |
| `carddemo-menu-generated` | 41 through `runTask`, 41 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `mainmenu/MainMenu.java` | the options, and the check on option 11 | none |
| `online/Menu.java` | shared: how an option is read and opened, for both menus | none |
| `service/Comen01cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-menu --work W
python3 tests/tools/java_cleanup.py prove carddemo-menu --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-menu/port
python3 tests/tools/java_cleanup.py prove carddemo-menu-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-menu/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The two scenarios not judged send option 0 or a blank one. The COBOL then uses 0 as a subscript, one before the
  table, so what it reads there is not defined. The case refuses them (`option-zero`, `option-blank`).
- A program that cannot be started abends the task, except option 11 when it is not installed.
- Going to the sign-on passes no session.
- The option field is numeric, so a terminal sends digits. Anything else counts as option 0 here, as in the scenarios
  that send `:` and `<` to the administrators' menu. **Known difference:** a digit followed by a
  non-digit, such as `1:`, is option 0 here, but by GnuCOBOL's MOVE rules it would be option 1. No scenario sends one.
- Left out, because no option can reach it: the "No access - Admin Only option" check (every option is open to users) and
  the "is coming soon" message (no program is called `DUMMY`). The COBOL makes the first check also for an option that is not
  in the list, with whatever lies past the table. No scenario sends an option from 13 to 99, where that leaves the record.
