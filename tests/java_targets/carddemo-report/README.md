# Target: CardDemo report request (CORPT00C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-report**

Transaction CR00 asks for a report of the transactions of this month, this year, or a period. Once the user confirms, the
program writes a batch job, line by line, to the queue `JOBS`.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `carddemo-report` | PROVED (32 scenarios through runTask; 32 through the facade, 32 entered by a facade method) |
| `carddemo-report-generated` | PROVED (51 scenarios through runTask; 51 through the facade, 51 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `reportrequest/ReportRequest.java` | the rules: which period, the checks of a typed one, and the confirmation | none |
| `reportrequest/EnteredDate.java` | a date in its three typed fields | none |
| `reportrequest/ReportJob.java` | the job itself | none |
| `online/Rejection.java` | shared: a message and the field it is about, which ends the turn | none |
| `service/Corpt00cService.java` | the CICS side, the call to the date check, and the entry points | through `online`; `CsutldtcService` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-report --work W
python3 tests/tools/java_cleanup.py prove carddemo-report --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-report/port
python3 tests/tools/java_cleanup.py prove carddemo-report-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-report/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- A part of a date that is no number becomes zero, and only the date check refuses it.
- A date the date check calls out of range (message 2513, before October 1582) is accepted.
- A period that ends before it starts is accepted.
- The closing mark `/*EOF` is written to the queue as well.
- When the queue fails half way, the lines already written stay there.
- Every ENTER writes `PROCESS ENTER KEY` to the job log.

## Left out, because the COBOL never gets there

- The sign-on screen as the place to return to when no program is named: every caller names one.
- The checks that a month, day or year is a number, and with them "Not a valid Year...": the fields have been made numbers
  just before.
- Sending the screen without erasing it: the switch for it is never set.
- Everything after a screen has been sent: the program returns to CICS there.

## Not covered by a scenario

- A date part with a decimal point inside its field, such as `.5`. The Java drops the
  decimals; the rule-based port rounds them and marks that as an assumption. IBM's behaviour is not settled here.
