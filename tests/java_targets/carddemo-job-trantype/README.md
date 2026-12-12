[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-job-trantype**

# A reload job (three IDCAMS steps) as Java

CardDemo's job TRANTYPE deletes the transaction type cluster (STEP05), defines it again (STEP10) and copies a flat
file into it (STEP15). There is no COBOL program: the job is control cards for IDCAMS.

**Evidence level: compared with GitGalaxy's IDCAMS model, not proven against a compiler.** GnuCOBOL has no IDCAMS, so
the case's oracle is the model (`det/idcams_model.py`), and the harness cannot take a hand-written IDCAMS step in
place of the port. The test below runs the target and the model on the same control cards and files instead. Nothing
here was run on z/OS.

## Layout (laid over `src/main/java/com/gitgalaxy/modernized/`)

| file | role | runtime use |
|---|---|---|
| `port/service/TrantypeJobService.java` | the job: the cluster's definition and the three steps | none |
| `port/vsam/KsdsReload.java` | delete, define and load, with their condition codes and refusals | none |
| `port/vsam/RecordStore.java` | the datasets by name; a one-file-per-dataset adapter | none |

The service takes a `RecordStore`; which store a Spring application wires in is not written here.

## Against the forged job

| | forged job (today) | target |
|---|---|---|
| a step | `steps.idcams(...)` holding the step's control cards as a string | a method call |
| what runs it | the control-card interpreter `cobolrt/job/Idcams.java`: 1,177 code lines | 116 code lines in three files |
| cluster definition | parsed out of the card text at run time | one `Definition` record |

The line counts are not like for like: the interpreter handles far more commands and parameters than this job uses.

## What is kept

* `SET MAXCC = 0` after DELETE: a cluster that is not there is condition code 0.
* The three steps have no `COND`, so each runs whatever the one before answered.
* Keys compare as unsigned bytes (the data is EBCDIC and is never converted).
* A source that is empty, out of key order or holds a key twice is refused, as the model refuses it. A plain "read all,
  save all" rewrite would instead load them, or sort and drop without saying so.
* DEFINE of a name already in the catalog is condition code 12 and leaves the cluster alone.

## Sibling jobs

TRANCATG, DISCGRP and TCATBALF have the same three cards with another name, record length and key. The test loads each
through `KsdsReload` on its shipped file. Not covered: the reloads that also build alternate indexes or paths
(ACCTFILE, CARDFILE, CUSTFILE, XREFFILE, TRANFILE) and IDCAMS steps between program steps.

## What the translator would need to produce this

| target piece | det stage | status |
|---|---|---|
| `KsdsReload` | a fixed class emitted when a job's cards are DELETE, DEFINE CLUSTER, REPRO | needs design, mechanical |
| `Definition` values | read from the DEFINE cards; the forge already holds each step's deck (`idcams_deck`) | needs design, mechanical |
| the job service | one call per step, in JCL order | needs design |
| `RecordStore` adapter | the generated application's own VSAM stand-in | needs design |

## Prove it

```sh
eval "$(python tests/tools/equivalence_env.py --shell)"
python -m pytest tests/cobol_mainframe/test_java_target_idcams_10914.py
```

It needs JDK 17 and the fetched CardDemo corpus, and skips without them. 12 cases: the four jobs with the cluster
absent and with stale records, the three refused sources, and DEFINE of an existing cluster.
