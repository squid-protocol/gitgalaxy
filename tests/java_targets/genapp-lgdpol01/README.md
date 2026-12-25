# Target: GenApp delete policy (LGDPOL01, LGDPDB01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgdpol01**

LGDPOL01 takes a delete-policy request and passes it to LGDPDB01, which deletes the row from the Db2 `POLICY` table
and then LINKs LGDPVS01 to delete the record from the KSDSPOLY file. With
[`genapp-lgdpvs01/`](../genapp-lgdpvs01/README.md), this is the whole delete chain.

| record | copybook or program | Java |
|---|---|---|
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGDPVS01's target) | `errorlog/CaErrorMsg.java` |
| `Lgdpol01ErrorMsg` | LGDPOL01's own `ERROR-MSG`, 45 bytes | `errorlog/Lgdpol01ErrorMsg.java` |
| `Lgdpdb01ErrorMsg` | LGDPDB01's own `ERROR-MSG`, 87 bytes | `errorlog/Lgdpdb01ErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | folder laid over the det port | result |
|---|---|---|
| `genapp-lgdpol01` | this one | PROVED, 12/12 and 12/12 |
| `genapp-lgdpdb01` | this one | PROVED, 12/12 and 12/12 |
| `genapp-lgdpdb01-generated` | this one | PROVED, 19/19 and 19/19 |
| `genapp-lgdpol01` | this one and LGDPVS01's | PROVED, 12/12 and 12/12 |

As controls, two edited copies were not proved: one where LGDPOL01 also passes on `01IHOU`, and one where a failed
delete answers `91` for `90`.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/*.java` | domain records: the incident messages | no |
| `service/Lgdpol01Service.java` | `@Service` entry; nested `PolicyDeleteRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgdpdb01Service.java` | `@Service` entry; nested `PolicyDelete` holds the rules, nested `Request` the COMMAREA, DELETE, LINK and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports (`Lgdpdb01Program`,
`PolicyTable`, `Lgdpvs01Program`, `Incidents`).

## Against the det port

`java_likeness_score.code_markers`, the two det services against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 1329 | 477 |
| methods | 81 | 55 |
| 90th-percentile method lines | 21 | 11 |
| runtime calls per 100 lines | 37.9 | 28.5 |

The boundary code (COMMAREA codecs, the LINK to LGSTSQ) is still written twice, once in each service.

## Kept from the source

- Only LGDPOL01 upper-cases the request id. LGDPDB01 compares it as it arrives.
- A delete that finds no row (SQLCODE +100) is a failure: `90`, logged, and the file is not touched.
- A COMMAREA shorter than 28 bytes answers `98`; no COMMAREA at all abends `LGCA` after logging.
- LGDPOL01 returns whatever LGDPDB01 answered.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `Lgdpol01ErrorMsg`, `Lgdpdb01ErrorMsg`, `CaErrorMsg` | typed records from a message group and its FILLER literals |
| `DELETES.contains(...)` | an `EVALUATE` of literals as a set test |
| no working storage for items that only pass a value on | locals for storage |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgdpol01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgdpol01 --clean tests/java_targets/genapp-lgdpol01/port --work W
```

Use the same `--clean` folder for `genapp-lgdpdb01` and `genapp-lgdpdb01-generated`. For the whole chain, copy this
folder's `port/` and `genapp-lgdpvs01/port/` into one scratch directory and prove `genapp-lgdpol01` with it. Set
`JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
