# Shared classes of the CBSA programs

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **cbsa-common**

What the CBSA targets have in common. It is no target of its own: `java_cleanup.py prove` lays it down first (`--shared`),
then a target's own files. `cbsa-inqcust` is older and does not use it.

"From CardDemo" means the class was copied from [`carddemo-online`](../carddemo-online/README.md) with its package name changed,
and, for `Screen` and `ScreenMap`, parts CBSA has no use for taken out.

| file | role | from CardDemo | runtime use |
|---|---|---|---|
| `bank/Text.java`, `bank/Decimal.java` | fixed-width text; signed amounts | yes | none |
| `bank/Screen.java` | the fields of a screen, its cursor and colours | yes | none |
| `bank/ScreenMap.java` | one BMS map: its name, fields and class | yes | boundary |
| `bank/Entry.java` | runs a program for a caller without a CICS task | yes | boundary |
| `bank/BankTask.java` | the CICS commands the programs give, and how a service or a screen step is run | partly | boundary |
| `bank/AreaLayout.java` | reads and writes an object as a fixed-width area; leaves unchanged fields as they came | no | boundary |
| `bank/Commareas.java` | the areas of the services that other programs call | no | none |
| `bank/CustomerFile.java`, `bank/FileAnswer.java` | the customer file, and what a file command answers | no | boundary |
| `bank/Sqlca.java`, `bank/SqlAnswer.java` | the outcome of an SQL statement | no | boundary |
| `bank/AccountRows.java`, `bank/TransactionRows.java` | rows of the ACCOUNT and PROCTRAN tables | no | none |
| `bank/Incident.java` | what a program tells ABNDPROC about a failure | no | none |
