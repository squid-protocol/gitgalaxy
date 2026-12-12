# Target: CardDemo CODATE01, written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-codate01**

The Java we would like the translator to produce for CODATE01, a triggered MQ service under CICS: read the trigger
message, open three queues, answer each request with the system date and time until the queue stays empty, commit
between messages, report MQ failures to an error queue. It is proved against the same equivalence case as the
rule-based port (`tests/equivalence/carddemo-codate01`): 17 scenarios, and the same 17 again through the facade.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `date/DateInquiry.java` | the rules: open, answer, commit, report, close; records and the `Region` port | no |
| `date/ErrorReport.java` | the fixed-column error line | no |
| `service/Codate01Service.java` | the `@Service` entry and the CICS side of the port | the CICS runtime (boundary) |
| `service/Codate01Mq.java` | MQOD, MQMD, MQGMO, MQPMO and trigger-message byte layouts, and the MQ calls | yes (boundary) |

## Against the det port

Det port: `--style structured --typed --groups --idiomatic`, `Codate01Service` with its records class. Measured with
`java_likeness_score.code_markers`.

| | det port | target |
|---|---|---|
| code lines | 1,060 | 436 |
| runtime calls / 100 lines | 43.4 | 4.6 |
| byte-backed field share | 23% | 33% |
| paragraph dispatch markers / 100 lines | 2.5 | 0 |
| method lines, median | 12.5 | 5 |
| method lines, 90th percentile | 30 | 11 |
| methods over 60 lines | 3% | 0% |

The byte-backed share is higher in the target because it has few fields at all, and the MQ structures in
`Codate01Mq` stay bytes: they are what the calls take.

## Prove it

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` set to the corpora directory:

```
python3 tests/tools/java_cleanup.py prove carddemo-codate01 --clean tests/java_targets/carddemo-codate01/port --work W
```

## What the proof does and does not say

The oracle is GnuCOBOL with our CICS and MQ stubs, not z/OS or an IBM queue manager. The claim is for the 17
scenarios.

## Source behaviour kept

The target keeps these because the COBOL does them; fixing one is a decision for the program's owner.

- One message descriptor serves every GET and PUT, so an error message carries what the last request left in it.
- The answer goes to the fixed `CARD.DEMO.REPLY.DATE`, not to the request's reply-to queue, and the request's text is
  never read.
- A failed RETRIEVE moves RESP2 onto itself, so the second number in the message is always zero.
- A failed close of the reply queue is reported with the request queue's name.
- The open-queue flags are never cleared, so a queue that will not close makes the termination call itself until the
  run stops at 255 nested PERFORMs. The target counts the same depth and throws there. A rewrite would close each
  queue once; that changes what the run does.

## Stage map

| piece of the target | what would produce it | state |
|---|---|---|
| `Region` interface with one method per command and call, adapter keeping the exact command | `ports` stage (#10906, its `MqPorts` part) | prototype |
| `while (!drained)` instead of `4000-MAIN-PROCESS UNTIL NO-MORE-MSGS` | `structured` | promoted |
| `boolean drained` instead of a `"Y"` item behind `isNoMoreMsgs()` | typed lifting of 88-level flags to `boolean` fields | open |
| `Completion`, `Message`, `Trigger` records for condition code, reason code and message ids | typed result records on the MQ port | needs design |
| `ErrorReport` in place of `MQ-ERR-DISPLAY` and its moves | typed lifting of a group that is only displayed and sent | open |
| one `abandon(what, queue)` for the repeated move, PERFORM 9000, PERFORM 8000 | house-idiom folding | open |
| MQ structure codecs out of the service class | a per-program MQ adapter class with only the fields the program sets | needs design |
| no depth counter | needs judgement: it is there only for the source's runaway termination | not a det rule |
