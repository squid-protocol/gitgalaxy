# Target: GenApp add customer (LGACUS01, LGACDB01, LGACDB02), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgacus01**

LGACUS01 takes an add-customer request and passes it to LGACDB01. LGACDB01 takes a customer number from the named
counter, inserts the Db2 `CUSTOMER` row, LINKs LGACVS01 to write the customer file, and LINKs LGACDB02 to insert
the first password into `CUSTOMER_SECURE`. LGACVS01 has [its own target](../genapp-lgacvs01/README.md) and LGSTSQ
stays as the det port.

| record | copybook or program | Java |
|---|---|---|
| `CustomerDetails` | the request's nine customer items | nested in `service/Lgacdb01Service.java` |
| `Password` | the security fields of `CDB2AREA`, as LGACDB01 fills them | nested in `service/Lgacdb01Service.java` |
| `CaErrorMsg` | the `CA-ERROR-MSG` group (unchanged, as in LGICUS01's target) | `errorlog/CaErrorMsg.java` |
| `LgacErrorMsg` | the `ERROR-MSG` of the three programs, 45 and 71 bytes | `errorlog/LgacErrorMsg.java` |

## Proof

Through the #10922 loop. Each run replays the case's scenarios through `runTask` and again through the facade.

| case | result |
|---|---|
| `genapp-lgacus01` | PROVED, 8/8 and 8/8 |
| `genapp-lgacdb01` | PROVED, 9/9 and 9/9 |
| `genapp-lgacdb02` | PROVED, 11/11 and 11/11 |
| `genapp-lgacus01-generated` | PROVED, 25/25 and 25/25 |
| `genapp-lgacdb01-generated` | PROVED, 25/25 and 25/25 |
| `genapp-lgacdb02-generated` | PROVED, 27/27 and 27/27 |

As controls, three edited copies were not proved: one where the first password has state `Y`, one where an unknown
request id answers `00`, and one where LGACUS01 does not clear the policy count.

LGACUS01's `98` answer for a short COMMAREA is not judged. It writes `CA-NUM-POLICIES` at offset 90 before it checks
the length, so every COMMAREA short enough to fail the check is already refused at that write (register X23). A copy
with the check removed still proves.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `errorlog/*.java` | domain records | no |
| `service/Lgacus01Service.java` | `@Service` entry; nested `AddCustomerRequest` holds the rules, nested `Request` the COMMAREA, LINK and ABEND | yes (boundary) |
| `service/Lgacdb01Service.java` | `@Service` entry; nested `CustomerRegistration` holds the rules, nested `Request` the COMMAREA, counter, SQL, LINKs and ABEND | yes (boundary) |
| `service/Lgacdb02Service.java` | `@Service` entry; nested `PasswordRegistration` holds the rules, nested `Request` the COMMAREA, INSERT and ABEND | yes (boundary) |

The rule classes use no `cobolrt`: they reach the program's surroundings through ports.

## Against the det port

`java_likeness_score.code_markers`, the three det services against this folder:

| marker | det port | target |
|---|---|---|
| code lines | 3168 | 783 |
| methods | 125 | 88 |
| 90th-percentile method lines | 20 | 13 |
| runtime calls per 100 lines | 27.0 | 28.2 |

The share of runtime calls does not fall: what is left is mostly boundary code, and the COMMAREA codecs, the abend
handling and the LINK to LGSTSQ are written once in each service.

## Kept from the source

- LGACDB01 does not look at what LGACDB02 answers: a password that cannot be inserted still answers `00`.
- When the counter cannot be used, the row is inserted with `DEFAULT` and the number read back with
  `IDENTITY_VAL_LOCAL()`, whose SQLCODE is not checked.
- LGACDB02 checks no length: a short COMMAREA reaches the INSERT.
- LGACDB02 answers `99` to a request id other than `02ACUS`, and `98` when the INSERT fails.
- LGACUS01 sets `CA-NUM-POLICIES` to zero before it checks the length, and returns whatever LGACDB01 answered.
- No COMMAREA at all abends `LGCA` after logging.
- Without a COMMAREA, a database program's message text is moved over the whole of `EM-VARIABLE`, and the SQLCODE
  then goes into its last six bytes.
- `ABSTIME` is `PIC S9(8) COMP`, so only its last eight digits survive and every logged date falls in January 1900.

## Stage map

What a translator stage would have to do to write this from the det port:

| piece | stage |
|---|---|
| ports around each `EXEC CICS` / `EXEC SQL`, rules in a class with none | separate rules from I/O |
| `CustomerDetails` | the host variables of an `INSERT` as one typed record |
| `Password` | literals moved into a LINK's COMMAREA as a named constant record |
| `LgacErrorMsg` | a typed record from a message group and its FILLER literals |
| `Answer` enums | the return codes a program moves, as an enum |

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgacus01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgacus01 --clean tests/java_targets/genapp-lgacus01/port --work W
```

Use the same `--clean` folder for `genapp-lgacdb01`, `genapp-lgacdb02` and the three `-generated` cases. Set
`JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory. The cases need a local Db2.
