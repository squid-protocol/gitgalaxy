# Target: GenApp update policy (LGUPOL01, LGUPDB01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgupol01**

LGUPOL01 takes a policy update and LINKs LGUPDB01. LGUPDB01 locks the POLICY row with a cursor, refuses a request
whose last-changed stamp is stale, rewrites the endowment, house or motor row and then the policy row, and LINKs
LGUPVS01 for the VSAM file. LGSTSQ stays as the det port. LGUPVS01 has its
[own target](../genapp-lgupvs01/README.md).

| record | copybook or program | Java |
|---|---|---|
| `Policy`, `Endowment`, `House`, `Motor` | the request's policy sections (`LGPOLICY`, `LGCMAREA`) | `policy/PolicyUpdate.java` |
| `ReturnCode`, `RequestType` | `CA-RETURN-CODE`, `CA-REQUEST-ID` (enums) | `policy/PolicyUpdate.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGICUS01's target) | `errorlog/CaErrorMsg.java` |
| `LgupErrorMsg` | the `ERROR-MSG` of both programs | `errorlog/LgupErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgupol01` | PROVED, 17/17 and 17/17 |
| `genapp-lgupdb01` | PROVED, 22/22 and 22/22 |
| `genapp-lgupol01-generated` | PROVED, 31/31 and 31/31 |
| `genapp-lgupdb01-generated` | PROVED, 32/32 and 32/32 |

With this folder and `genapp-lgupvs01/port/` laid over the det port together, `genapp-lgupol01` also proves, 17/17.

As controls, three edited copies were not proved: one where the cursor close leaves a stale request's `02` in place,
one where an unknown request id skips the LINK, and one where LGUPDB01 LINKs LGUPVS01 with a shorter length.

LGUPOL01 compares `EIBCALEN`, which the oracle declares `S9(4)` with binary truncation: a 32500-byte COMMAREA reads
as 2500. The target and the det port follow the oracle. z/OS calibration has not checked this.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/*.java`, `policy/PolicyUpdate.java` | domain records and enums | no |
| `service/Lgupol01Service.java` | `@Service` entry; nested `PolicyUpdateRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgupdb01Service.java` | `@Service` entry; nested `PolicyUpdateTransaction` holds the rules, nested `Request` the COMMAREA, SQL, cursor and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the two det services and their record classes against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 2074 | 797 |
| methods | 105 | 96 |
| 90th-percentile method lines | 15 | 11 |
| runtime calls per 100 lines | 34.5 | 18.4 |

## Kept from the source

- A close that works (`SQLCODE 0`) answers `00` over `01` (no row), `02` (stale) or `90`, and LGUPVS01 is still LINKed.
- A failed endowment, house or motor update closes the cursor and returns with no LINK, so it too answers `00`.
- The POLICY update's own `SQLCODE` is not tested, only that of the re-read of the last-changed stamp.
- An unknown request id answers `99` and still LINKs LGUPDB01.
- `CA-PAYMENT` is moved to its host variable and never written to Db2.
- The `FETCH` lists six host variables for the cursor's five columns.
- No COMMAREA at all abends `LGCA` after logging.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `PolicyUpdate` | each policy section of a redefined COMMAREA as one typed record |
| `ReturnCode`, `RequestType` | a status or request field with a closed set of literals as an enum |
| `LockedPolicy` | a `FOR UPDATE` cursor as one object: open, fetch, update current, close |
| `LgupErrorMsg` | a typed record from a message group and its FILLER literals |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgupdb01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgupdb01 --clean tests/java_targets/genapp-lgupol01/port --work W
```

Use the same `--clean` folder for `genapp-lgupol01` and the two `-generated` cases. Set `JAVA_HOME` to a JDK 17 and
`GITGALAXY_MAINFRAME_CORPORA` to the corpora directory. The cases need a local Db2.
