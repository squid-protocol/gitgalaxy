# Target: GenApp add policy (LGAPOL01, LGAPDB01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgapol01**

LGAPOL01 takes a new policy and LINKs LGAPDB01. LGAPDB01 inserts the POLICY row, takes the number and last-changed
stamp Db2 gave it, inserts the endowment, house, motor or commercial row, and LINKs LGAPVS01 for the VSAM file.
LGSTSQ stays as the det port. LGAPVS01 has its [own target](../genapp-lgapvs01/README.md).

| record | copybook or program | Java |
|---|---|---|
| `Policy`, `Endowment`, `House`, `Motor`, `Commercial`, `Cover` | the request's policy sections (`LGPOLICY`, `LGCMAREA`) | `policy/PolicyAdd.java` |
| `ReturnCode`, `RequestType` | `CA-RETURN-CODE`, `CA-REQUEST-ID` with `DB2-POLICYTYPE` (enums) | `policy/PolicyAdd.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGAPVS01's target) | `errorlog/CaErrorMsg.java` |
| `LgapErrorMsg` | the `ERROR-MSG` of both programs | `errorlog/LgapErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgapol01` | PROVED, 11/11 and 11/11 |
| `genapp-lgapdb01` | PROVED, 16/16 and 16/16 |
| `genapp-lgapol01-generated` | PROVED, 35/35 and 35/35 |
| `genapp-lgapdb01-generated` | PROVED, 40/40 and 40/40 |

With this folder and `genapp-lgapvs01/port/` laid over the det port together, `genapp-lgapol01` (11/11) and
`genapp-lgapol01-generated` (35/35) also prove.

As controls, three edited copies were not proved: one where an unknown customer answers `90` instead of `70`, one that
drops the endowment's padding data, and one where LGAPDB01 LINKs LGAPVS01 with a shorter length.

LGAPDB01 reads `EIBCALEN` as the oracle declares it, `S9(4)` with binary truncation: a 32500-byte COMMAREA reads as
2500, which sets how much padding data an endowment stores. The target and the det port follow the oracle. z/OS
calibration has not checked this.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/*.java`, `policy/PolicyAdd.java` | domain records and enums | no |
| `service/Lgapol01Service.java` | `@Service` entry; nested `PolicyAddRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgapdb01Service.java` | `@Service` entry; nested `PolicyAddTransaction` holds the rules, nested `Request` the COMMAREA, SQL, LINK and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the two det services and their record classes against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 2030 | 723 |
| methods | 87 | 86 |
| 90th-percentile method lines | 20 | 11 |
| runtime calls per 100 lines | 36.5 | 18.8 |

## Kept from the source

- LGAPOL01 asks only for the 28-byte header. The request id and the length each kind needs are LGAPDB01's checks.
- An unknown request id answers `99` and returns: no row, no LINK.
- A POLICY insert that fails answers `70` for an unknown customer (`-530`), else `90`, logs and returns.
- A failed endowment, house, motor or commercial insert answers `90`, logs and abends `LGSQ`, which backs out the
  POLICY row.
- The `SQLCODE` of the read of the new last-changed stamp is never tested.
- The customer number and policy number pass through `S9(9) COMP` host variables: nine digits of ten.
- An endowment stores what the request carries past byte 152, at most the 3900 characters of `WS-VARY-CHAR` (a longer
  one is out of range in the source, which IBM leaves undefined).
- No COMMAREA at all abends `LGCA` after logging.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `PolicyAdd` | each policy section of a redefined COMMAREA as one typed record |
| `ReturnCode`, `RequestType` | a status or request field with a closed set of literals as an enum |
| `Cover` | a repeated peril/premium pair of fields as one record |
| `Endowment.padding` | a `VARCHAR` host structure whose length comes from `EIBCALEN` as an optional string |
| `LgapErrorMsg` | a typed record from a message group and its FILLER literals |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgapdb01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgapdb01 --clean tests/java_targets/genapp-lgapol01/port --work W
```

Use the same `--clean` folder for `genapp-lgapol01` and the two `-generated` cases. Set `JAVA_HOME` to a JDK 17 and
`GITGALAXY_MAINFRAME_CORPORA` to the corpora directory. The cases need a local Db2.
