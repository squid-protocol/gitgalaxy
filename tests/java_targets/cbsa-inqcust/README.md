# Target: CBSA INQCUST, written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **cbsa-inqcust**

The Java we would like the translator to produce for INQCUST. It is proved against the same equivalence case as the
rule-based port (`tests/equivalence/cbsa-inqcust`): 30 scenarios, and the same 30 again through the REST facade.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `customer/Customer.java`, `CustomerKey.java` | domain records (customer, key; dates as day/month/year) | no |
| `customer/InquiryStatus.java` | the outcome flags the caller sees (success, failure reason) | no |
| `customer/CustomerFile.java` | the port the rules read the file through | no |
| `customer/CustomerInquiry.java` | the program's rules: random / last / by number, retries, NOTFND handling | no |
| `service/InqcustService.java` | the `@Service` CICS entry (same public contract as the det port) | compile options only |
| `service/InqcustCommarea.java` | COMMAREA binding: DTO / raw bytes / LINK area / exact length | yes (boundary) |
| `service/InqcustCics.java` | CICS adapter: CUSTOMER commands, DELAY, abend exit, RANDOM | yes (boundary) |
| `service/AbendInfo.java` | the ABNDINFO record for ABNDPROC | yes (boundary) |

## Against the det port (P2, #10822 part 2)

| | det port | target |
|---|---|---|
| code lines | 1,003 | 674 |
| runtime calls / 100 lines | 50.75 | 18.4 |
| paragraph dispatch markers / 100 lines | 5.5 | 0 |
| methods over 60 lines | 9% | 0 |

## Prove it

1. Take a det port of the case (for its `cobolrt/` and the ABNDPROC files):
   `python3 tests/tools/det_port.py run cbsa-inqcust --work W --style structured --typed --groups --idiomatic`.
2. Copy `W/cbsa-inqcust/port` and drop `service/InqcustService*` from the copy.
3. Lay `port/` from here over the copy, then run:

```
python3 tests/tools/equivalence.py run cbsa-inqcust --port <that dir>
```

with `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` set to the corpora directory.
