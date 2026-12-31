# Target: CardDemo administrators' menu (COADM01C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-adminmenu**

The menu for administrators, transaction CA00: it lists six options and hands over to the program of the one chosen.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | scenarios passed |
|---|---|
| `carddemo-adminmenu` | 38 through `runTask`, 38 through the facade |
| `carddemo-adminmenu-generated` | 58 through `runTask`, 58 through the facade |
| `carddemo-adminmenu-linked` | 6 through `runTask`, 6 through the facade |

## Layout

| file | role | runtime use |
|---|---|---|
| `adminmenu/AdministratorMenu.java` | the options | none |
| `online/Menu.java` | shared: how an option is read and opened, for both menus | none |
| `service/Coadm01cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-adminmenu --work W
python3 tests/tools/java_cleanup.py prove carddemo-adminmenu --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-adminmenu/port
python3 tests/tools/java_cleanup.py prove carddemo-adminmenu-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-adminmenu/port
python3 tests/tools/java_cleanup.py prove carddemo-adminmenu-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-adminmenu/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- A program that is not installed gives "This option is not installed ...", also when it is the sign-on after PF3. Any
  other failure abends the task.
- After that message for an option, the session already says that the next screen is new. So the next key only shows
  the menu again, and what was typed is lost.
- Going to the sign-on passes no session.
- The option field is numeric, so a terminal sends digits. Anything else counts as option 0 here, as in the scenarios
  that send `:` and `<` to the administrators' menu. **Known difference:** a digit followed by a
  non-digit, such as `1:`, is option 0 here, but by GnuCOBOL's MOVE rules it would be option 1. No scenario sends one.
- Left out, because no option can reach it: the test for a program called `DUMMY`.
