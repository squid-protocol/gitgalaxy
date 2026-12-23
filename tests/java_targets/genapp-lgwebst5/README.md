# Target: GenApp statistics collector (LGWEBST5), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgwebst5**

LGWEBST5 (transaction `SSST`) restarts itself every minute. It records the seconds since its last run, QUERYs the
customer number counter and the request counters, and replaces a TS queue per figure with three items: the value now,
the value before and the difference.

| record | copybook or program | Java |
|---|---|---|
| `StatisticsCounter` | the counter name, `'GENA'` + request id + return code | `statistics/StatisticsCounter.java`, the same file as in the LGSETUP and LGASTAT1 targets |

## Proof

Through the #10922 loop. The run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgwebst5` | PROVED, 4/4 and 4/4 |

Edited copies of this target, each with one change:

| change | result |
|---|---|
| the last run's time defaults to another value | not proved (`first-interval`) |
| the interval between runs keeps its sign | not proved (`first-interval`) |
| the difference of a figure keeps its sign | not proved (`rates-fall`) |
| a success counter that cannot be read counts as zero | not proved (`queue-and-counter-missing`) |
| the restart is after two minutes | not proved (`statistics`) |
| an inquiry is totalled as an add | not proved (`statistics`) |
| each queue gets a fresh read area | not proved (`queue-and-counter-missing`) |
| every failure counter is misnamed | not proved (`queue-and-counter-missing`) |
| one failure counter (`01ICUS`) is misnamed | **proved** |
| the `GENAOTHER` counter is misnamed | **proved** |
| `ASSIGN APPLID` is left out | **proved** |

**What the case does not compare.** `QUERY COUNTER` is not an event, so a counter's name is checked only where its
value reaches a queue. A failure counter's value is published nowhere. It reaches a queue only when the next success
counter cannot be read, which the case arranges once (`01DCOM`, after `01ACOM`'s failures). The other failure counter
names and `GENAOTHER` are read from the source. `ASSIGN APPLID` is not observed.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `statistics/StatisticsCounter.java` | domain record | no |
| `service/Lgwebst5Service.java` | `@Service` entry; nested `Collection` holds the rules and the table of requests, nested `Request` the clock, TS queues, counters and START | yes (boundary) |

The rule class uses no `cobolrt`: it reaches the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the det port's folder against this one:

| marker | det port | target |
|---|---|---|
| code lines | 1513 | 272 |
| methods | 83 | 30 |
| 90th-percentile method lines | 9 | 8 |
| runtime calls per 100 lines | 44.4 | 14.7 |

## Kept from the source

- A counter that cannot be read leaves `CountVal` as it was, so the last value read is counted again.
- A queue that cannot be read leaves the area as it was: the figure before is then what was last written from it.
- A counter's value is received in `PIC S9(8) COMP`; the successes are summed in nine digits, each kind in eight.
- The interval and the differences are moved to unsigned items, so only their magnitude is written.
- `ABSTIME` is `PIC S9(8) COMP`, so only eight digits of it survive.
- The failure total and the list of symbols are built and never used. The target drops them and keeps the queries.
- Interval queue items that are not digits are undefined by IBM; no scenario holds one.

## Stage map

| piece | stage |
|---|---|
| ports around each `EXEC CICS`, rules in a class with none | separate rules from I/O |
| 36 numbered counter items and their repeated paragraphs as a table of requests and one loop | roll repeated statements over numbered items into a loop over typed values |
| one `publish` for the rate queues | keep a PERFORMed paragraph as one method with parameters |
| results that nothing reads are left out | dead-store removal |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgwebst5 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgwebst5 --clean tests/java_targets/genapp-lgwebst5/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
