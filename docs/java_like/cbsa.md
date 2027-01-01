# CBSA in readable Java: does the work carry over?

[GitGalaxy](../../README.md) / [docs](../README.md) / [java_like](README.md) / **cbsa**

The readable-Java work so far was done on CardDemo. This page checks it on a second application. Three CBSA programs were written as
readable Java on 2027-01-01, with the engine as it was that day, and everything that had to be done by hand was noted.

**Answer: partly.** The engine gaps are the same ones, so closing them should help both applications. But the solutions that were
found on CardDemo are not in the engine. They had to be copied or written again.

This is a baseline, not the test. Three more programs (DELCUS, DBCRFUN, BNK1CRA) were set aside before any Java was written. They are
for a trial after the engine changes.

## Size

Code lines without comments, blank lines and imports. "Rule-based" is the program's generated service.

| program | kind | COBOL | rule-based | readable | passed |
|---|---|---|---|---|---|
| [UPDCUST](../../tests/java_targets/cbsa-updcust/README.md) | VSAM | 208 | 613 | 114 | 59 scenarios |
| [DELACC](../../tests/java_targets/cbsa-delacc/README.md) | Db2 | 437 | 1,474 | 147 | 54 scenarios |
| [BNK1DAC](../../tests/java_targets/cbsa-bnk1dac/README.md) | screen | 789 | 2,411 | 246 | 82 scenarios |
| **total** | | **1,434** | **4,498** | **507** (+ 635 shared) | 195 |

- The shared classes are larger than the three programs together. Of their 635 lines, 169 are five CardDemo classes copied over.
- None of the three passed at the first attempt on its main case. UPDCUST passed on attempt 6, DELACC on 4, BNK1DAC on 2.
- The reference side is GnuCOBOL with a CICS stub, not z/OS. One model wrote all of it, after seeing the CardDemo targets.

## What had to be done by hand

"CardDemo" and "GenApp" say whether their targets have hand-written code for the same thing.

| gap in the generated code | here | CardDemo | GenApp |
|---|---|---|---|
| COMMAREA classes cannot read or write their own bytes (see item 1 below) | `AreaLayout`, 106 lines, and a layout per area | yes | yes |
| helpers that fit any application are in one application's package | 169 lines copied | yes | not shared there |
| sending and receiving a screen | in `BankTask` | yes | yes |
| no screen class with named, typed fields | `AccountScreen` | yes | not checked |
| creating an object takes one setter call per field | 55 setter calls | yes | not checked |
| a number field that holds something else | null, in `AreaLayout` | yes | not checked |
| Db2 repositories take and return maps, though row classes are generated | `AccountRows`, `TransactionRows` | no Db2 target | yes |
| the same area gets another class in each program that declares it | `keep` in `Bnk1dacService` copies 13 fields | not checked | not checked |
| the block that logs a failure and abends | `Incident`, `BankTask.report` | no | no |

The last row is a habit of CBSA's own. It belongs in CBSA's Java, not in the engine.

## The harness expects two things of the code's shape

Neither is about behaviour, and both cost attempts:

- It reads the area back from a service field whose name starts with `s_DFHCOMMAREA`.
- It looks for SQL calls in the service's own file. In another class, 3 of DELACC's 14 scenarios were reported as not judged.

## What to build, in this order

1. **A codec in the COMMAREA classes**, as the record classes have. All three applications need it. **Built on 2027-01-01**:
   `fromRecord`, `toRecord`, and `fieldsWithoutNumber`, which names the number fields that hold no number. The generator could
   already write such a codec (`toCommarea`), but only did so where one program's area is converted into another's, and that one
   does not keep a number field's odd bytes. In the ten scanned applications 170 of 190 layouts have it. The others are 16 PL/I
   structures and 4 with a table. A pointer has IBM's 4 bytes unless the caller names another width: the reference runs are
   compiled for 64 bits, where it has 8. The CBSA targets now use it, and their hand-written layouts are gone: 1,142 lines became 1,054. The tables on this page show the baseline.
2. **The general helpers as a library** of the generated project: text, amounts, the entry, screens, and the plain CICS commands.
3. **Create an object or a key in one call**, for records, COMMAREA classes and Db2 rows alike.
4. **Db2 repositories that use the row classes.** CBSA and GenApp need it.
5. **A field enum for each screen map.**

A record as it is before its first read, which the plan also had, was not needed here. It can wait.
