# Target: CardDemo SORTTEST step STEP05R (DFSORTST), written by hand

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-sort-sorttest**

The Java we would like the translator to produce for the batch job SORTTEST, step STEP05R: a DFSORT step, not a COBOL
program. `SORT FIELDS=(TRAN-CARD-NUM,A)` with `INCLUDE COND=(TRAN-PROC-DT,EQ,PARM-DATE)` reads SORTIN, keeps the
transactions of one day and writes them to SORTOUT in card-number order. The engine lowers the step to the 61-line
`DFSORTST.cbl` (an input procedure, a SORT, an output procedure); the target is proved against the same equivalence
case as the rule-based port (`tests/equivalence/carddemo-sort-sorttest`): SORTOUT 20/20 records equal, RETURN-CODE 0,
and the `sortin-eof` fault run (the second READ of SORTIN ends the file) equal. It passed on the first proof run.

This is the first target for a **utility step**: there is no program logic, only a selection and an order, so the
whole job is two rules and the file I/O around them.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | runtime use |
|---|---|---|
| `transaction/TransactionSort.java` | the two rules: the INCLUDE test (date equals 2022-06-02) and the card-number order (stable); `Transaction` as a record | none |
| `service/DfsortstService.java` | the `@Service` step: `runBatch(dds, parm)` (same contract as the det port), the input procedure, the sort and the output procedure as three plain steps | none |
| `service/SortFiles.java` | SORTIN read in order, SORTOUT written; each I/O once through `CobolFiles`, returning its FILE STATUS | boundary |
| `service/SortRecords.java` | the 350-byte record: card number (offset 263, 16 zoned digits), process date (offset 305, 10 characters) | boundary (`CobolRecords`) |

## Against the det port (P2 profile)

Measured with `code_markers` in `tests/tools/java_likeness_score.py`. The det side is `service/DfsortstService.java`.

| | det port | target |
|---|---|---|
| code lines | 215 | 148 (rules 12, step 43, boundary 93) |
| runtime calls / 100 lines | 26.05 | 2.03 (three `CobolRecords` calls: two codec reads in `SortRecords`, the charset lookup in the step) |
| paragraph dispatch markers / 100 lines | 0 | 0 |
| byte-backed field share | 88.2% | 0% |
| methods / median lines | 11 / 10 | 18 / 4 |
| methods over 60 lines | 0% | 0% |

The size gap is smaller than for the other targets (about 1.5x against 2x to 3x) because the det port is already short:
most of its bulk is the fixed prelude (storage images, CICS and EIB plumbing for a batch program) that the target does
not have. The measure flatters the target less here than on READACCT: there is little domain to model.

## What the sort means, and what the target keeps

- The key is a signed zoned number (`S9(16)` at offset 263), so it orders as a number, not as EBCDIC text; the
  collating sequence plays no part. `TransactionSort` orders by `BigDecimal`.
- Equal keys: the lowering assumes no EQUALS (register F4), the case has one record per card, and Java's sort is stable.
  The target does not claim an order the case cannot show.
- Like the det port, the step ignores the status of OPEN and CLOSE, and stops on any READ status other than success or
  end of file and any WRITE status other than success (the det port throws `Hole`, the target an
  `IllegalStateException`; IBM abends here and neither models it).
- SORTIN is read as fixed 350-byte records; a trailing partial record is dropped, as in `DetFiles.Sequential`. The
  concatenated-DD case (`DatasetResolver.parts`) is not handled by the target; the case has none.

## What the translator would need to produce this

| target piece | det stage | status |
|---|---|---|
| `@Service` step with constructor injection and `runBatch(dds, parm)` | det port | **exists** |
| the INCLUDE condition as a predicate on a named field | the DFSORT lowering (`det/dfsort.py`) already holds the condition as a structure: emit a method instead of an `IF` in an input procedure | **needs design, mechanical** |
| SORT FIELDS as a `Comparator` on typed keys instead of `Sort` over a 366-byte area with a `Field.zoned` lambda | the lowering knows each key's position, length and type (`ZD`, `CH`); emit the comparator from it | **needs design, mechanical** |
| input and output procedures collapsed: `READ ... RELEASE` becomes a filtered list, `RETURN ... WRITE` a loop over the sorted list | idiom recognition on the lowered shape; because the lowering produces the shape, this one is generated from the control statements, not recognised | **needs design (small)** |
| `Transaction` as a record with the whole record carried through | #10822 typed records; here only two fields are read, so a partial record decode | **in flight** |
| file port over byte[] records (`SortFiles`) | same as READACCT: follows once FD records are typed | **needs design (small)** |
| names (`TransactionSort`, `PROCESS_DATE`) | SYMNAMES gives `PARM-DATE`; the class name needs a person or a model | **needs judgement** |

**Summary:**
- A DFSORT step is the easiest shape so far: the lowering already has the selection and the keys as data, so the
  clean Java can be generated from the control statements directly, with no recognition of COBOL idioms.
- The same shape holds for the five sibling sort cases (`carddemo-sort-combtran`, `-creastmt`, `-creastmt-padded`,
  `-prtcatbl`, `-tranrept`), which add a second input, a composed key or an output record the sort builds.
  Those are not covered by this target.

## Prove it

1. Take a det port of the case (for its `cobolrt/` and the project's other files):
   `python3 tests/tools/det_port.py run carddemo-sort-sorttest --work W --style structured --typed --groups --idiomatic`.
2. Copy `W/carddemo-sort-sorttest/port` and drop `service/Dfsortst*` from the copy.
3. Lay `port/` from here over the copy, then run:

```
python3 tests/tools/equivalence.py run carddemo-sort-sorttest --port <that dir>
```

with `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` set to the corpora directory.
