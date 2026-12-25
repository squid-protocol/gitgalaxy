# Target: GenApp add policy to the file (LGAPVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgapvs01**

LGAPVS01 writes one 64-byte policy record to the KSDSPOLY file. The record's layout depends on the policy's type
(commercial, endowment, house or motor). When the WRITE fails it answers return code `80`, logs two messages through
LGSTSQ and returns without abending.

This target uses the estate's shared domain records, the ones `shared_domain.py` plans (#10907):

| record | copybook or program | Java |
|---|---|---|
| `PolicyKey` | `WF-Policy-Key`, 21 bytes (also declared by LGDPVS01 and LGUPVS01) | `policy/PolicyKey.java` |
| `PolicyInfo` | `WF-Policy-Info`, 64 bytes; its `REDEFINES` views become one `sealed` interface with a record each | `policy/PolicyInfo.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group that GenApp's programs each declare the same way | `errorlog/CaErrorMsg.java` |
| `Lgapvs01ErrorMsg` | LGAPVS01's own `ERROR-MSG` | `errorlog/Lgapvs01ErrorMsg.java` |

Proof on case `genapp-lgapvs01` through the #10922 loop: PROVED, 14/14 scenarios through `runTask` and 14/14 through
the facade. As controls, a copy that answers `81` instead of `80` was not proved, and neither was a copy that swaps
the make and model of the motor view.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `policy/PolicyKey.java` | domain record: the file's key | no |
| `policy/PolicyInfo.java` | domain record: the key and the view for the policy's type | no |
| `errorlog/CaErrorMsg.java` | domain record: the COMMAREA copy on the error log, 99 bytes | no |
| `errorlog/Lgapvs01ErrorMsg.java` | domain record: date, time, policy, customer, RESP, RESP2; 101 bytes | no |
| `service/Lgapvs01Service.java` | `@Service` entry; nested `PolicyAdd` holds the rule, nested `Request` the COMMAREA, WRITE and LINK | yes (boundary) |

The rule reads as: take the request's key, pick the view for its type, add the policy; if the response is not normal,
answer `80` and report the failure. It reaches CICS through two ports, `Policies` and `Failure`.

The other det files (the LGSTSQ service and the file stores) stay as det wrote them.

## Kept from the source

- Numbers in the record (`WF-B-Status`, `WF-H-Value` and the like) are kept as the characters the record holds, moved
  by the COBOL numeric `MOVE` at the boundary.
- Two fields are cut short, as the COBOL `MOVE` cuts them: the life assured (31 bytes to 30) and the house name (20
  to 9).
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgapvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgapvs01 --clean tests/java_targets/genapp-lgapvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
