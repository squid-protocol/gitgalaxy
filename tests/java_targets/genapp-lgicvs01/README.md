# Target: GenApp customer inquiry from the file (LGICVS01), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **genapp-lgicvs01**

LGICVS01 answers one customer number from the KSDSCUST file. It reads the lowest and highest number from the TS queue
`GENACNTL`, draws a number between them, and reads the first record at or above it. A terminal task gets the answer on
the screen, a LINKed one in its COMMAREA.

It is part of the GenApp set on domain records (#10907), but it shares none of the other targets' records: it uses only
the customer number of the file record, keeps the generated `CaCustomerNum` entity, and logs no errors.

| record | program | Java |
|---|---|---|
| `CustomerNumberRange` | `WS-Cust-Low` / `WS-Cust-High` | `customer/CustomerNumberRange.java` |
| `HighCustomerAnswer` | `WRITE-MSG-H` with `WRITE-MSG-High`, 24 bytes | `customer/HighCustomerAnswer.java` |

Proof through the #10922 loop: PROVED on `genapp-lgicvs01` (terminal) and on `genapp-lgicvs01-linked`, each 9/9
scenarios through `runTask` and 9/9 through the facade. As controls on `genapp-lgicvs01`, a copy that reads the low
number from the 15th character of the queue item instead of the 14th was not proved, and neither was a copy that
answers the drawn number instead of the number found.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | uses cobolrt? |
|---|---|---|
| `customer/CustomerNumberRange.java` | domain record: the range to draw from | no |
| `customer/HighCustomerAnswer.java` | domain record: the answer | no |
| `service/Lgicvs01Service.java` | `@Service` entry; nested `CustomerInquiry` holds the rule, nested `Request` the COMMAREA, queue, file and terminal | yes (boundary) |

The rule reads as: note who called, take the range from the queue and add the items it lacks, draw a number, find the
first customer at or above it, and send or return it. It reaches CICS through three ports, `Session`, `ControlQueue`
and `Customers`.

The other det files (the file stores and the task factory) are not used by this service.

## Kept from the source

- Item 1 of the queue is only tested for being there; a `LOW CUSTOMER` or `HIGH CUSTOMER` text in it is not read.
- A missing low or high item is written with `LENGTH` past its `FROM` item. The proof's oracle writes the label and
  spaces (register X6, assumed: IBM writes the storage that follows the item, which is the number's position here), so
  the Java does the same. Compare this on z/OS before relying on the queue's content.
- The queue's two numbers are read at different offsets (after 13 and after 14 characters), one for each label.
- The drawn number is a `PIC 9(8) COMP` item, so only its last eight digits survive.
- A read that fails answers the drawn number, with no error.
- The terminal's input is received and not used.

## Prove it

```
python3 tests/tools/java_cleanup.py brief genapp-lgicvs01 --work W
python3 tests/tools/java_cleanup.py prove genapp-lgicvs01 --clean tests/java_targets/genapp-lgicvs01/port --work W
python3 tests/tools/java_cleanup.py brief genapp-lgicvs01-linked --work W
python3 tests/tools/java_cleanup.py prove genapp-lgicvs01-linked --clean tests/java_targets/genapp-lgicvs01/port --work W
```

Set `JAVA_HOME` to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory.
