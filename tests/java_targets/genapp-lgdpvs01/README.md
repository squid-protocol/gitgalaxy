# Target: GenApp delete policy from the file (LGDPVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgdpvs01**

LGDPVS01 deletes one policy record from the KSDSPOLY file, by the key it builds from the request. A failed delete
answers return code `81`, logs two messages through LGSTSQ and returns, without an abend.

It uses the same domain records as [`genapp-lgupvs01/`](../genapp-lgupvs01/README.md) where the source declares the
same group (#10907):

| record | copybook or program | Java |
|---|---|---|
| `PolicyKey` | `WF-Policy-Key`, 21 bytes (unchanged) | `policy/PolicyKey.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged) | `errorlog/CaErrorMsg.java` |
| `Lgdpvs01ErrorMsg` | LGDPVS01's own `ERROR-MSG` | `errorlog/Lgdpvs01ErrorMsg.java` |

The program only deletes by key, so it needs no `PolicyInfo`.

Proof on case `genapp-lgdpvs01` through the #10922 loop: PROVED, 9/9 scenarios through `runTask` and 9/9 through the
facade. As controls, a copy that answers `80` for `81` was not proved, and neither was a copy that reads the policy's
type from the third character of `CA-REQUEST-ID` instead of the fourth.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `policy/PolicyKey.java` | domain record: the file's key | no |
| `errorlog/CaErrorMsg.java` | domain record: the COMMAREA copy on the error log, 99 bytes | no |
| `errorlog/Lgdpvs01ErrorMsg.java` | domain record: date, time, policy, customer, RESP, RESP2; 102 bytes | no |
| `service/Lgdpvs01Service.java` | `@Service` entry; nested `PolicyDelete` holds the rule, nested `Request` the COMMAREA, DELETE, LINK and ABEND | yes (boundary) |

The rule reads as: take the request's key and delete that record; on a response that is not normal, answer `81` and
report the failure. It reaches CICS through two ports, `Policies` and `Failure`.

The other det files (the LGSTSQ service and the file stores) stay as det wrote them.

## Kept from the source

- A delete that works answers nothing: the program never sets `CA-RETURN-CODE` to `00`.
- A failed delete does not abend, unlike the update in LGUPVS01: it answers `81`, logs and returns.
- The return code is set before the error is logged, so the logged COMMAREA copy carries `81`.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgdpvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgdpvs01 --clean tests/java_targets/genapp-lgdpvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
