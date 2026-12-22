# Target: GenApp policy key inquiry from the file (LGIPVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgipvs01**

LGIPVS01 takes a policy type and a customer number, and reads the first record of the KSDSPOLY file at or above them
(a generic read on the first 11 bytes of the key). A policy of the asked type is answered with its key; another type,
or a failed read, with `Policy Bad=`. A terminal task gets the answer on the screen; a task started by a distributed
program link gets it in its COMMAREA.

It is part of the GenApp set on domain records (#10907) and uses the shared `PolicyKey` of the other file targets. It
reads nothing of the record past its key, so it needs no `PolicyInfo`. It logs no errors.

| record | program | Java |
|---|---|---|
| `PolicyKey` | `PART-KEY` (type and customer) and the first 21 bytes of `CA-AREA` | `policy/PolicyKey.java` |
| `PolicyInquiryAnswer` | `WRITE-MSG-TEXT` with `WRITE-MSG-KEY`, 32 bytes | `policy/PolicyInquiryAnswer.java` |

Proof through the #10922 loop: PROVED on `genapp-lgipvs01` (7/7 scenarios through `runTask` and through the facade)
and on `genapp-lgipvs01-linked` (5/5 and 5/5). As controls on `genapp-lgipvs01`, a copy that answers a policy of any
type was not proved, and neither was a copy that blanks the `X` of the `Policy Bad=` key.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `policy/PolicyKey.java` | domain record, the same file as in the other policy targets | no |
| `policy/PolicyInquiryAnswer.java` | domain record: the answer | no |
| `service/Lgipvs01Service.java` | `@Service` entry; nested `PolicyKeyInquiry` holds the rule, nested `Request` the COMMAREA, file and terminal | yes (boundary) |

The rule reads as: take the question, find the first policy at or above it, keep it if it has the asked type, and send
or return the answer. It reaches CICS through two ports, `Session` and `PolicyFile`.

## Kept from the source

- The `Policy Bad=` answer shows type `X` (the item's initial value, never moved over) and 13 in both numbers.
- A customer number shorter than ten digits is right-aligned with leading zeros (MOVE into `PIC 9(10)`).
- A linked caller's key is always the 11 bytes of `COMMA-DATA`; a terminal's length is what was typed, less 6.
- A terminal line too short to give a positive length is a reference modification IBM leaves undefined. The Java keeps
  the det port's `ref`, and no scenario runs it.
- The `ASSIGN SYSID` answer is not used.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgipvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgipvs01 --clean tests/java_targets/genapp-lgipvs01/port --work W
python3 tests/tools/java_cleanup.py brief genapp-lgipvs01-linked --work W
python3 tests/tools/java_cleanup.py prove genapp-lgipvs01-linked --clean tests/java_targets/genapp-lgipvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
