# Target: GenApp update policy in the file (LGUPVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgupvs01**

LGUPVS01 reads one 64-byte policy record of the KSDSPOLY file for update and rewrites it from the request. A failed
read answers return code `81` and abends `LGV3`; a failed rewrite answers `82` and abends `LGV4`. Both first log two
messages through LGSTSQ.

This target reuses the shared domain records of [`genapp-lgapvs01/`](../genapp-lgapvs01/README.md) unchanged (#10907):

| record | copybook or program | Java |
|---|---|---|
| `PolicyKey` | `WF-Policy-Key`, 21 bytes | `policy/PolicyKey.java` |
| `PolicyInfo` | `WF-Policy-Info`, 64 bytes; its `REDEFINES` views become one `sealed` interface with a record each | `policy/PolicyInfo.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group that GenApp's programs each declare the same way | `errorlog/CaErrorMsg.java` |
| `Lgupvs01ErrorMsg` | LGUPVS01's own `ERROR-MSG` | `errorlog/Lgupvs01ErrorMsg.java` |

Proof on case `genapp-lgupvs01` through the #10922 loop: PROVED, 13/13 scenarios through `runTask` and 13/13 through
the facade. As controls, a copy that abends `LGV9` for `LGV3` was not proved, and neither was a copy that reads the
house name one byte late.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `policy/PolicyKey.java` | domain record: the file's key | no |
| `policy/PolicyInfo.java` | domain record: the key and the view for the policy's type | no |
| `errorlog/CaErrorMsg.java` | domain record: the COMMAREA copy on the error log, 99 bytes | no |
| `errorlog/Lgupvs01ErrorMsg.java` | domain record: date, time, customer, RESP, RESP2; 101 bytes | no |
| `service/Lgupvs01Service.java` | `@Service` entry; nested `PolicyUpdate` holds the rule, nested `Request` the COMMAREA, READ, REWRITE, LINK and ABEND | yes (boundary) |

The rule reads as: take the request's key, pick the view for its type, read the record for update, rewrite it; on a
response that is not normal, answer the code, report the failure and abend. It reaches CICS through two ports,
`Policies` and `Failure`.

The other det files (the LGSTSQ service and the file stores) stay as det wrote them.

## Kept from the source

- The record that was read is not used: the rewrite is built from the request alone, so a field the request leaves
  blank is blanked in the file.
- The error message's policy number stays blank: the program never moves it.
- Numbers in the record are kept as the characters the record holds, moved by the COBOL numeric `MOVE` at the boundary.
- Two fields are cut short, as the COBOL `MOVE` cuts them: the life assured (31 bytes to 30) and the house name (20
  to 9).
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgupvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgupvs01 --clean tests/java_targets/genapp-lgupvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
