# Target: GenApp add customer to the file (LGACVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgacvs01**

LGACVS01 writes one customer record to the KSDSCUST file. When the WRITE fails it answers return code `80`, logs two
messages through LGSTSQ and abends `LGV0`.

This target uses the estate's shared domain records, the ones `shared_domain.py` plans (#10907):

| record | copybook or program | Java |
|---|---|---|
| `CaErrorMsg` | the `CA-ERROR-MSG` group that GenApp's programs each declare the same way | `errorlog/CaErrorMsg.java` |
| `Lgacvs01ErrorMsg` | LGACVS01's own `ERROR-MSG` (other programs declare a different one, so the name says whose) | `errorlog/Lgacvs01ErrorMsg.java` |

Proof on case `genapp-lgacvs01` through the #10922 loop: PROVED, 9/9 scenarios through `runTask` and 9/9 through the
facade. The scenarios include a duplicate key, no space, an I/O error, a short COMMAREA and no terminal. As a control, a
copy that answers `81` instead of `80` was not proved.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/CaErrorMsg.java` | domain record: the COMMAREA copy on the error log, 99 bytes | no |
| `errorlog/Lgacvs01ErrorMsg.java` | domain record: date, time, customer number, RESP, RESP2; 85 bytes | no |
| `service/Lgacvs01Service.java` | `@Service` entry; nested `CustomerFileAdd` holds the rule, nested `Request` the COMMAREA, WRITE, LINK and ABEND | yes (boundary) |

The rule reads as: add the customer; if the response is not normal, answer `80`, report the failure and abend `LGV0`.
It reaches CICS through two ports, `Customers` and `Failure`, and each adapter keeps the exact command.

The other det files (the LGSTSQ service and the file stores) stay as det wrote them.

## Kept from the source

`ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900. The
target does the same on purpose.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgacvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgacvs01 --clean tests/java_targets/genapp-lgacvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
