# Target: CBSA update customer (UPDCUST), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **cbsa-updcust**

Changes the name, the address or both of a customer in the VSAM customer file.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `cbsa-updcust` | PROVED (59 scenarios through runTask; 59 through the facade, 59 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `customerupdate/CustomerUpdate.java` | the rules: the title check and what may change | none |
| `service/UpdcustService.java` | the COMMAREA and the entry points | through `bank` |

The rest comes from the shared package, [`cbsa-common`](../cbsa-common/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief cbsa-updcust --work W
python3 tests/tools/java_cleanup.py prove cbsa-updcust --work W \
    --shared tests/java_targets/cbsa-common/port --clean tests/java_targets/cbsa-updcust/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- The first word of the name is the title. Only its first nine letters are checked, so "Professorial" passes.
- A name or an address that starts with a space counts as not given, whatever follows the space.
- The sort code in the request is ignored: the program uses its own.
- Whether there is anything to change is checked only after the record has been read for update.

## Kept for the test harness

The private field `s_DFHCOMMAREA` in the service has no use in the program. For scenarios that start the program without a caller,
the harness looks the area up by that name.
