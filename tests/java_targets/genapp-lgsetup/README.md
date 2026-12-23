# Target: GenApp application reset (LGSETUP), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgsetup**

LGSETUP is a terminal transaction. It takes the last customer number (typed, or a default), deletes the TS queues,
writes the control queue, deletes and defines the named counters, and sends the highest customer number back.

| record | copybook or program | Java |
|---|---|---|
| `StatisticsCounter` | the statistics counter names (the same file as [LGASTAT1's](../genapp-lgastat1/README.md)) | `statistics/StatisticsCounter.java` |

## Proof

Through the #10922 loop. The run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgsetup` | PROVED, 2/2 and 2/2 |

As controls, two edited copies were not proved: one that writes a queue record one byte longer, and one with a
different default customer number (seen in the text written and sent).

**The counters are not proved.** `DELETE COUNTER` and `DEFINE COUNTER` are not events. Two more edited copies are
still proved: one defines the statistics counters in another order, and one defines every counter under another name
with another value. The counter names and values are read from the source and no case compares them. `DELETEQ TS` is
not an event either (the case notes say so), and no scenario reads the deleted queues.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `statistics/StatisticsCounter.java` | domain record | no |
| `service/LgsetupService.java` | `@Service` entry; nested `ApplicationReset` holds the rules, nested `Request` the terminal, queues and counters | yes (boundary) |

The rule class uses no `cobolrt`: it reaches the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the det service and its record class against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 1244 | 181 |
| methods | 107 | 21 |
| 90th-percentile method lines | 6 | 10 |
| runtime calls per 100 lines | 28.4 | 17.7 |

## Kept from the source

- The typed number is taken only when more than five bytes were received.
- The `LOW` and `HIGH` queue records are longer than their `FROM` items and are written padded, as the oracle does
  (register X6, assumed). The two records that hold the numbers are never written to the queue.
- The text sent is 24 bytes, so it runs on into the next item and carries the highest customer number.
- No response code is acted on.

## Stage map

| piece | stage |
|---|---|
| ports around each `EXEC CICS`, rules in a class with none | separate rules from I/O |
| the queue names, and the counter defines written out one by one, as lists and a loop | a repeated statement over literals as data |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgsetup --work W
python3 tests/tools/java_cleanup.py prove genapp-lgsetup --clean tests/java_targets/genapp-lgsetup/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
