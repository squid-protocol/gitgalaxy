# Target: GenApp inquire customer (LGICUS01, LGICDB01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgicus01**

LGICUS01 takes an inquire-customer request and passes it to LGICDB01, which reads one row of the Db2 `CUSTOMER`
table into the COMMAREA.

| record | copybook or program | Java |
|---|---|---|
| `CustomerDetails` | the nine `CUSTOMER` columns (unchanged, as in LGUCUS01's target) | `customer/CustomerDetails.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGDPDB01's target) | `errorlog/CaErrorMsg.java` |
| `LgicErrorMsg` | the `ERROR-MSG` of both programs, 45 and 71 bytes | `errorlog/LgicErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgicus01` | PROVED, 6/6 and 6/6 |
| `genapp-lgicdb01` | PROVED, 18/18 and 18/18 |
| `genapp-lgicus01-generated` | PROVED, 21/21 and 21/21 |
| `genapp-lgicdb01-generated` | PROVED, 23/23 and 23/23 |

As controls, two edited copies were not proved: one where a customer that is not found answers `00`, and one where
LGICUS01 does not clear the policy count.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `customer/CustomerDetails.java`, `errorlog/*.java` | domain records | no |
| `service/Lgicus01Service.java` | `@Service` entry; nested `CustomerInquiryRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgicdb01Service.java` | `@Service` entry; nested `CustomerInquiry` holds the rules, nested `Request` the COMMAREA, SELECT and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports (`Lgicdb01Program`,
`CustomerTable`, `Incidents`). `CustomerInquiry.Answer` names the four return codes.

## Against the det port

`java_likeness_score.code_markers`, the two det services against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 1880 | 474 |
| methods | 79 | 54 |
| 90th-percentile method lines | 21 | 11 |
| runtime calls per 100 lines | 25.2 | 24.1 |

The share of runtime calls hardly moves: what is left is mostly boundary code, and the COMMAREA codecs and the LINK
to LGSTSQ are written twice, once in each service.

## Kept from the source

- LGICDB01 signs its error message ` LGICUS01`.
- A row that is not found (+100) and a deadlock or timeout (-913) both answer `01`, with nothing logged.
- Any other SQLCODE answers `90` and logs the message and the first 90 bytes of the COMMAREA.
- The `CUSTOMER` columns are nullable. A NULL is SQLCODE -305: the items before it are already in the COMMAREA and
  stay there. No scenario has a NULL column, so this is kept by the adapter but not tested.
- A COMMAREA shorter than 90 bytes answers `98`; no COMMAREA at all abends `LGCA` after logging.
- Without a COMMAREA, LGICDB01's message text is moved over the whole of `EM-VARIABLE`, and the SQLCODE then goes
  into its last six bytes.
- LGICUS01 sets `CA-NUM-POLICIES` to zero before it checks the length, and returns whatever LGICDB01 answered.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `CustomerDetails` | the host variables of a `SELECT ... INTO` as one typed record |
| `LgicErrorMsg` | a typed record from a message group and its FILLER literals |
| `CustomerInquiry.Answer` | the return codes of an `EVALUATE SQLCODE` as an enum |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgicus01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgicus01 --clean tests/java_targets/genapp-lgicus01/port --work W
```

Use the same `--clean` folder for `genapp-lgicdb01` and the two `-generated` cases. Set `JAVA_HOME` to a JDK 17 and
`GITGALAXY_MAINFRAME_CORPORA` to the corpora directory. The cases need a local Db2.
