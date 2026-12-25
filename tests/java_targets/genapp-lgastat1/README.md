# Target: GenApp transaction statistics (LGASTAT1), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgastat1**

LGASTAT1 takes a request id and return code from an event's channel (or a COMMAREA), writes the statistics' start
time to a TS queue the first time, and GETs the named counter that counts that pair.

| record | copybook or program | Java |
|---|---|---|
| `StatisticsCounter` | the counter name, `'GENA'` + request id + return code, and the folding of both | `statistics/StatisticsCounter.java` |

## Proof

Through the #10922 loop. The run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgastat1` | PROVED, 8/8 and 8/8 |

As controls, two edited copies were not proved: one that writes the start time when the queue already exists, and one
that reads an empty `EIBCALEN` wrongly.

**The counter is not proved.** `GET COUNTER` is not an event and the program discards its value. A third edited copy,
which does not fold `02ACUS` into `01ACUS`, is still proved. The counter's name, and the folding of request ids and
return codes, are read from the source and no case compares them.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `statistics/StatisticsCounter.java` | domain record | no |
| `service/Lgastat1Service.java` | `@Service` entry; nested `TransactionStatistics` holds the rules, nested `Request` the channel, COMMAREA, queue, clock and counter | yes (boundary) |

The rule class uses no `cobolrt`: it reaches the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the det service and its record class against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 557 | 180 |
| methods | 36 | 19 |
| 90th-percentile method lines | 10 | 9 |
| runtime calls per 100 lines | 30.2 | 25.6 |

## Kept from the source

- Only the second `GET CONTAINER`'s response is tested; the first one's is not.
- `EIBCALEN` is read as the oracle declares it, `S9(4)` with binary truncation.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive.
- The counter's value is discarded, and a missing counter is ignored.

## Stage map

| piece | stage |
|---|---|
| ports around each `EXEC CICS`, rules in a class with none | separate rules from I/O |
| `StatisticsCounter` | a resource name built from fields as a typed value with its own rules |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgastat1 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgastat1 --clean tests/java_targets/genapp-lgastat1/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
