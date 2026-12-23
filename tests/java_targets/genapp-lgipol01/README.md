# Target: GenApp inquire policy (LGIPOL01, LGIPDB01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgipol01**

LGIPOL01 takes a policy inquiry and LINKs LGIPDB01. LGIPDB01 reads one endowment, house, motor or commercial policy
of a customer from Db2, or walks a cursor over the commercial policies of a customer or a postcode, and writes the
answer into the COMMAREA. LGSTSQ stays as the det port.

| record | copybook or program | Java |
|---|---|---|
| `Common`, `Endowment`, `House`, `Motor`, `Commercial`, `Peril` | the answer's policy sections (`LGPOLICY`, `LGCMAREA`) | `policy/PolicyDetails.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGICUS01's target) | `errorlog/CaErrorMsg.java` |
| `LgipErrorMsg` | the `ERROR-MSG` of both programs | `errorlog/LgipErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgipol01` | PROVED, 19/19 and 19/19 |
| `genapp-lgipdb01` | PROVED, 56/56 and 56/56 |
| `genapp-lgipol01-generated` | PROVED, 42/42 and 42/42 |
| `genapp-lgipdb01-generated` | PROVED, 58/58 and 58/58 |

As controls, three edited copies were not proved: one that stops the customer cursor after one row, one that writes
the motor policy's end marker one byte early, and one where LGIPOL01 LINKs with a shorter COMMAREA.

The generated cases also refuted a first version that compared the raw COMMAREA length. The programs compare
`EIBCALEN`, which the oracle declares `S9(4)` with binary truncation: a 32500-byte COMMAREA reads as 2500, so a long
endowment answers `98`. The target and the det port follow the oracle. z/OS calibration has not checked this.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/*.java`, `policy/PolicyDetails.java` | domain records | no |
| `service/Lgipol01Service.java` | `@Service` entry; nested `PolicyInquiryRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgipdb01Service.java` | `@Service` entry; nested `PolicyInquiry` holds the rules, nested `Request` the COMMAREA, SQL, cursors and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the two det services against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 3189 | 882 |
| methods | 205 | 93 |
| 90th-percentile method lines | 15 | 8 |
| runtime calls per 100 lines | 43.5 | 14.5 |

## Kept from the source

- The endowment's length test and end-marker position are `S9(4)`: they keep four digits of the padding length.
- A COMMAREA too short for the policy answers `98` with nothing moved. The two cursor paths check no length.
- A cursor writes each row over the one before, so the caller sees the last row. No end marker follows.
- The customer cursor stops after 21 rows; the postcode cursor has no limit.
- A fetch that keeps failing with a negative SQLCODE is fetched again: the loop ends only on a positive one.
- `02ICOM` looks a commercial policy up by policy number alone, and answers with its customer number.
- A commercial policy answers its request, start and renewal dates as the last-changed, issue and expiry dates.
- LGIPOL01 answers `00` before the LINK and returns whatever LGIPDB01 wrote.
- No COMMAREA at all abends `LGCA` after logging.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `PolicyDetails` | each policy section of a redefined COMMAREA as one typed record |
| `Hosts` (a statement's host variables, declared in `INTO` order) | host variables and indicators as locals of their one statement |
| the cursor paths | `OPEN` / `FETCH` loop / `CLOSE` as one cursor object and one loop |
| `LgipErrorMsg` | a typed record from a message group and its FILLER literals |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgipdb01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgipdb01 --clean tests/java_targets/genapp-lgipol01/port --work W
```

Use the same `--clean` folder for `genapp-lgipol01` and the two `-generated` cases. Set `JAVA_HOME` to a JDK 17 and
`GITGALAXY_MAINFRAME_CORPORA` to the corpora directory. The cases need a local Db2.
