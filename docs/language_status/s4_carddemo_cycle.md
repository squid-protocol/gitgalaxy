# CardDemo operating cycle (S4 step 1, #11324, part of #8888)

Evidence level: hand-wired first cut. Every leg is proven COBOL-vs-Java by its own existing case; the wiring between
legs is `tests/tools/s4_cycle.py`'s, not a job case's and not read from the JCL. The oracle is GnuCOBOL plus our stub,
not z/OS. Burned estate only (CardDemo).

## Design note

**Nightly chain** (#8878, proven as one job case in `tests/equivalence/jobs/carddemo-nightly.json`): POSTTRAN (CBTRN02C)
-> INTCALC (CBACT04C) -> TRANBKP -> COMBTRAN -> CREASTMT -> TRANIDX.

**What the batch touches that the online side also touches** (shared VSAM, from the cases' dataset lists):

| Dataset | Batch | Online |
|---|---|---|
| TRANSACT (KSDS) | POSTTRAN writes; TRANBKP / COMBTRAN / CREASTMT / TRANIDX read | COTRN01C / COTRN00C read; COTRN02C, COBIL00C write |
| ACCTDAT (KSDS) | POSTTRAN and INTCALC read and REWRITE | COACTVWC reads; COACTUPC and COBIL00C REWRITE |
| TCATBAL, CARDXREF | POSTTRAN, INTCALC read (POSTTRAN writes TCATBAL) | COBIL00C / COTRN02C read XREF |

**Online shape.** Pseudo-conversational: each screen is one task that ends in `RETURN TRANSID COMMAREA`, and CardDemo's
case harness runs one task per scenario, each from the case's seed. A LINK chain does not occur between these programs
(`carddemo-*-linked` cases are menu / sign-on only).

**Smallest cycle touching both sides** (batch writes, online reads): POSTTRAN then COTRN01C (one task: look up one
transaction). **The cycle run here is one step longer so the hand-off runs both ways:**

1. POSTTRAN (batch): 264 daily transactions posted, 41 rejected.
2. COTRN01C (online, transaction CT01): a posted id shows the batch's record (carrying the batch's process timestamp); a
   rejected id, which IS in CardDemo's shipped seed, is "Transaction ID NOT found", so the data really came from the batch.
3. COBIL00C (online, CB00): account 1's balance 1288.10 (posted by the batch) is shown, then paid: TRANSACT gets a new
   record and ACCTDAT's balance is REWRITten to zero.
4. INTCALC (batch): reads the ACCTDAT the online payment wrote and the TCATBAL POSTTRAN wrote: account 1's balance goes
   0 -> 14.5 (record digits `00000000145`, interest on the zeroed balance), where the batch alone gives 1288.10 plus interest.

Data is handed over once: each leg's COBOL-side output (`TRANFILE.out`, `ACCTFILE.out`, `TCATBALF.out`, the CICS
scenario's post-task `files/` dataset) becomes the next leg's dataset `input` on both sides.

Run: `eval "$(python tests/tools/equivalence_env.py --shell)"; python tests/tools/s4_cycle.py run --work <scratch>`
(about 50 s).

## Result

All four legs prove: POSTTRAN (RC 4 / 4, ACCTFILE 50, TCATBALF 100, TRANFILE 264, DALYREJS 41 records equal), COTRN01C
(2 scenarios, COBOL and Java facade, 3/3 events each), COBIL00C (2 scenarios, 3/3 and 4/4 events, facade too), INTCALC
(RC 0 / 0, ACCTFILE 50, TRANSACT 50 records, SYSOUT 302 lines equal).

## Slice 2: the cycle as a job case

A job case can now hold a CICS task (`cics` on a step: one scenario, and the files it hands in and out), so the wiring
is `tests/equivalence/jobs/carddemo-job-s4-billpay.json`, not the script's. COBIL00C's TRANSACT write is carried
through TRANBKP, COMBTRAN and TRANIDX. Each step is judged on both sides on what the step before left on the COBOL side.
Run: `python tests/tools/equivalence.py run carddemo-job-s4-billpay --keep <fresh scratch dir>` (equivalence
environment as above; it exits 1, see the last row).

| Step | Result (2026-12-21) |
|---|---|
| POSTTRAN | equal: ACCTFILE 50, TCATBALF 100, TRANFILE 264, DALYREJS 41 records |
| COBIL00C task (CICS) | equal: 4/4 events (facade too), ACCTDATA 50, TRANSACT 265 records; 14/16 paragraphs, 16/48 branches |
| COTRN01C task (CICS) | equal: 3/3 events (facade too), TRANSACT 265 records; 6/9 paragraphs, 7/24 branches |
| INTCALC | equal: ACCTFILE 50, TRANSACT (SYSTRAN) 50 records |
| TRANBKP | equal: FILEOUT 265 records, the payment's record among them |
| COMBTRAN SORT | equal: 315 records (265 + 50) |
| COMBTRAN STEP10 | equal |
| TRANIDX | equal on an ASSUMED outcome (IDC1646I, #10496), as in the nightly |

Job: 45/49 paragraphs, 103/182 branches. It reads **NOT proven over 8 of 8 steps**, only because of TRANIDX's assumed
outcome. The payment's record reaches the rebuilt TRANSACT KSDS and its alternate-index path.

The view step is online -> online: COTRN01C is fed the TRANSACT the payment task left, and TRANBKP is fed the one the
view left. The case's own scenarios cannot name the payment's id (the run creates it), so the job step types that
screen (`cics.scenario` as `{name, aid, commarea, receive}`; an existing case scenario is still named by string). The
map it sent when this was measured carried id `0000000996722788`, "BILL PAYMENT - ONLINE" and the amount 1288.10, the balance the batch
posted. The id is written in the job case: if posting changes it, the view shows "not found" on both sides and the
step still reads equal, so equality alone does not say the record was found.

## First break at each hand-off (slice 1)

| Hand-off | First break, by name |
|---|---|
| Batch -> online (POSTTRAN TRANFILE -> COTRN01C TRANSACT) | Job harness: `check_job` refuses "a cics step is not modelled in a job case" (`equivalence_job.py`). Not a data break: hand-wired, the bytes carry and both sides agree. |
| Online -> batch (COBIL00C ACCTDAT -> INTCALC ACCTFILE) | Same refusal. The CICS case holds the post-task file per scenario only (`scenarios/<name>/files/`), so the hand-over reads it from the COBOL side's scenario directory by path; nothing hands a CICS task's datasets to the next step. |
| Online -> online (a sequence of screens) | Not run: each scenario starts from the case's seed, so a second task does not see the first task's writes (COBIL00C's "show-balance" then "pay" are two seeds). The pseudo-conversational sequence across tasks is not carried by the harness. |
| Both sides, one hand-over | The Java side is given the COBOL side's bytes (the same claim as the job harness's feeds). No break. |

Not yet in the cycle: CREASTMT (IBM ends it with ICE043A, as in the nightly), and COTRN02C / COACTUPC as writers.

## Slice 3: S4 measured

`tests/tools/s4_cycle_proofs.py` records S4 per JCL job (`tests/fixtures/s4_cycle_proofs.json`; the rule is in
[definition_of_done.md](definition_of_done.md)). The batch jobs of the cycle now run through their generated Spring Batch
jobs: POSTTRAN and INTCALC with their ported programs, TRANBKP and COMBTRAN from
`tests/equivalence/jobs/carddemo-job-s4-billpay.forged.json`, where TRANBKP starts from the TRANSACT the view task left.

| Job | S4 |
|---|---|
| POSTTRAN, INTCALC, TRANBKP, COMBTRAN | yes |
| TRANIDX | no: its outcome is ASSUMED (IDC1646I, #10496) |

Each task states what its last screen holds (`cics.shows`), so the gap named in slice 2 is closed: with an id that does not
exist typed in the view, both sides still agree, and the step now fails because the screen does not hold the payment.

## Slice 4: the authorization cycle, over one IMS database

`tests/equivalence/jobs/carddemo-job-s4-authorizations.json` runs CardDemo's pending-authorization application. The IMS
database DBPAUTP0 is handed from step to step (`tests/tools/equivalence_job_ims.py`): each step starts from the bytes the
step before it left, and a step that would go back to its own seed is refused.

| Step | What it does with the one new authorization |
|---|---|
| CP00 (COPAUA0C, online, started by a message) | declines a purchase on account 17, replies 05 / 4100, stores it |
| CPVS (COPAUS0C, online) | lists it as the account's third, declined |
| UNLDPADB, UNLDGSAM | unload it: 21 accounts, 203 authorizations |
| LOADPADB | loads an empty database from the two files UNLDPADB wrote; the JCL of both jobs names them |
| CPVD (COPAUS1C, online) | marks it as fraud |
| CBPAUP0J | purges it with the other expired ones: 224 segments become 182 |

UNLDPADB, UNLDGSAM, LOADPADB and CBPAUP0J are at S4. REPRTEST reaches it at the end of the first-day cycle, where it unloads
the TRANSACT that COTRN02C added to.

Stated by the case, not by CardDemo: the order; that DBPAUTP0 is emptied before the load; a purge after 13 days (the JCL's
card says 0). DL/I is the harness stub (register family I), not IMS.

Not in a cycle: TRANFILE. Its shipped file is one record of binary zeros, and an online task that reads it computes on
invalid digits, which GnuCOBOL and z/OS need not treat alike.

## Slice 5: the transaction-type cycle, over one Db2 table

`tests/equivalence/jobs/carddemo-job-s4-transaction-types.json` hands CARDDEMO.TRANSACTION_TYPE from step to step
(`tests/tools/equivalence_job_db2.py`): each step's tables are loaded from the rows the step before it left, then dumped and
compared with them before it runs. A step that would go back to its own seed is refused.

| Step | What it does |
|---|---|
| MNTTRDB2 | adds types 08 and 09, corrects the description of 06 |
| CTLI (COTRTLIC, online) | filtered on 08, lists the type the job added |
| CTTU (COTRTUPC, online) | adds type 20 |
| TRANEXTR | unloads both tables: 10 types, 18 categories |
| TRANTYPE | loads its cluster from the file TRANEXTR wrote: 10 records, type 20 among them |

MNTTRDB2 is at S4. TRANEXTR and TRANTYPE are at S4 (assumed): the record bytes of the unload are assumed (register F7), and
TRANTYPE reads them.

Stated by the case, not by CardDemo: the order; MNTTRDB2's input, which CardDemo does not ship; what is typed on the screens.
Its step case deletes type 07, whose table has no categories beside it there; in the cycle the categories are present, and
Db2 refuses it. Db2 is Db2 LUW, not Db2 for z/OS.

Not in the cycle: TRANCATG. It loads the category unload, and no online task writes that table.

## CBSA: the account cycle

`tests/equivalence/jobs/cbsa-job-s4-accounts.json` hands CBSA's Db2 table ACCOUNT from step to step, as slice 5 does.

| Step | What it does |
|---|---|
| BANKDATA | defines its two clusters, generates 10,000 customers and 25,046 accounts (the JCL's own PARM) |
| OCRA (BNK1CRA, online) | credits 100.50 to account 1; the screen shows 156780.27, the generated balance plus the credit |
| BTCHSQL | lists the table: 25,046 rows, that balance among them |

BANKDATA is at S4. BTCHSQL is at S4 (assumed): its report's layout is assumed (register Q11).

Stated by the case, not by CBSA: the order, and what is typed on the screen.

## GenApp and Example Health: one-way

Their only operating jobs (GENAVSAM, GENADB2; HCZMDB2, two members of that name) build files and Db2 tables. Neither estate ships
a batch job that reads what an online program wrote, so no both-ways cycle exists to prove. **Owner ruling 2026-12-24:** for these
two estates only (`s4_cycle_proofs.ONE_WAY`), batch to online counts as S4, and the report labels it one-way. The job case says
`"one_way": true`; every other S4 condition is unchanged.

| Job case | Batch job | Online tasks that read what it left | S4 |
|---|---|---|---|
| `genapp-job-s4-vsam` | GENAVSAM | SSC1 updates customer 5 in KSDSCUST; SSP1 updates motor policy 3 in KSDSPOLY | proven |
| `genapp-job-s4-db2` | GENADB2 | SSC1 shows customer 7; SSP1 shows motor policy 3 | assumed (Q12) |
| `hcaz-job-s4-patient` | HCZMDB2 (`DB2CRE.jcl`) | HCP1 shows patient 2; HCT1 the patient's thresholds | assumed (Q12) |
| `hcaz-job-s4-patient-db1s` | HCZMDB2 (`@DB2CRE.jcl`) | the same | assumed (Q12) |

- GENAVSAM and GENADB2 are two chains on purpose: a task that read both would make GENAVSAM rest on GENADB2's assumption. The two
  tasks after GENAVSAM start their Db2 tables from their cases' own seed.
- The ladder counts by JOB name, so HCZMDB2 is credited only when both members' cases pass.
- A table with an identity column is handed on only while its counter has not moved (every number below START WITH): its position is
  not in the dump. So no task here adds a customer or a patient.
- Not run: HCM1, the medication list. The one patient the job gives medications has three, and HCIMDB01 stores the second while the
  table's count (OCCURS DEPENDING ON) is still 1. IBM leaves that undefined; the harness refuses it.

## The bill payment cycle all-Java (2026-12-24)

By default both sides of a step read what the COBOL side left. `"java_chain": true` on a job case makes the Java side of
every step read what the Java side of the step before wrote (`tests/tools/equivalence_job_java.py`); the COBOL chain is
unchanged and is still what each step is compared with. `carddemo-job-s4-billpay` runs that way: 8 steps equal, 11
hand-overs (files and generations), and no record's bytes differ from the COBOL side's at any of them. It adds no job to the
S4 count, and TRANIDX stays assumed.

**What it found.** The first run failed at INTCALC. CBTRN02C (POSTTRAN) creates a category balance with INITIALIZE, which
leaves the record's FILLER as the last READ INTO left it; the committed port wrote spaces. The comparison counts FILLER bytes
apart (`filler_differs`, 50 of 100 records), so POSTTRAN passed. CBACT04C DISPLAYs the whole record, and its SYSOUT differed. The
port now carries the FILLER. What z/OS leaves there is on the calibration list (#6492).

The key refuses by name what it does not carry: a batch step's queue, an FTP or TXT2PDF step, a restart, an IBM stop.

`carddemo-job-s4-first-day` runs all-Java too, with no change to the harness: 24 steps equal (its files are loaded from the
shipped data, five online tasks, the daily jobs and the report), 31 hand-overs, no record's bytes differ, and the case is
proven over all 24 steps.

## CBSA, GenApp and Example Health all-Java (2026-12-24)

Their five cycles hand on Db2 tables, so the Java side has a second hand-over: the Java run of a step starts from the rows the
Java run before it left, held in side tables of its own (schema `GGHANDJ`). A DSNTIAD job hands on the tables its generated job
built, BTCHSQL's generated job reads the tables Java left, and BANKDATA's whole generated job runs its own IDCAMS steps.

| Case | Steps | Hand-overs | Rows or records that differ |
|---|---|---|---|
| `cbsa-job-s4-accounts` | 5 equal | 3 (25,046 accounts twice) | 0 |
| `genapp-job-s4-vsam` | 3 equal | 4 | 0 |
| `genapp-job-s4-db2` | 3 equal | 14 | 0 |
| `hcaz-job-s4-patient` | 3 equal | 4 | 0 |
| `hcaz-job-s4-patient-db1s` | 3 equal | 4 | 0 |

No difference was found. That the check would show one: with a patient's first name changed in the table Java's first step left,
HCP1's screen and COMMAREA differ on the Java side and the cycle fails. The assumed steps (Q11, Q12) stay assumed, and no job is
added to the S4 count.

## The authorizations and the transaction types all-Java (2026-12-24)

CardDemo's last two cycles, and with them every cycle, run all-Java.

| Case | Steps | Hand-overs | Rows or records that differ |
|---|---|---|---|
| `carddemo-job-s4-authorizations` | 7 equal | 7 (an IMS database of 224 segments, two unload files) | 0 |
| `carddemo-job-s4-transaction-types` | 5 equal | 6 (two Db2 tables, one unloaded file) | 0 |

The Java run of a step that reads DBPAUTP0 starts from the segments Java's earlier step left, in batch and online. TRANEXTR's
generated job unloads the tables Java left, and TRANTYPE loads the file it wrote. A planted change shows in both: another
transaction id in the database COPAUA0C's Java left makes COPAUS0C's screen differ, and another description in the table
COTRTUPC's Java left makes TRANEXTR's unloaded file differ. A queue is never handed on: each task's messages are its case's own.

**S5** (owner ruling 2026-12-24) records this: a job credited at S4 in a cycle whose whole Java chain was equal. The same
record holds both rungs (`tests/fixtures/s4_cycle_proofs.json`, `s5` per estate). It says that each step's Java works on what
the Java before it wrote. It does not say that one deployed Java system ran by itself: the harness still runs the steps one by one.

## SORTTEST joins the first-day cycle (2026-12-24)

SORTTEST (`samples/jcl`) keeps, from the newest TRANSACT backup, what was processed on the date in its own control card,
2022-06-02. COTRN02C's transaction is now given that date, still inside TRANREPT's window, and REPRTEST's backup carries it: the
job writes that one record of 316, on both sides. The cycle is 25 steps and 32 hand-overs, all equal, and SORTTEST is at S5.

## The full business day (2026-12-31)

`tests/equivalence/jobs/carddemo-job-s4-business-day.json` is the first-day cycle carried on to the statement run, the statement as
a PDF, and the FTP job. All 31 steps are equal and the all-Java chain has 40 hand-overs, no record's bytes differing.

| Step added | Result |
|---|---|
| CREASTMT-PADDED (DELDEF01, STEP010 padded, STEP020, CBSTM03A) | equal: 316 records sorted; STMTFILE 1,266 and HTMLFILE 6,676 records |
| TXT2PDF1 | equal: 16 pages, 1,266 lines in place, read by our reader, pdftotext and Ghostscript |
| FTPJCLS | equal: the one file on the test server, byte for byte |

Account 24's statement holds the ZIP COACTUPC confirmed, the night's interest and the purchase COTRN02C added.

**It is not CardDemo as shipped, and it adds nothing to the S4 or S5 count.**

- IBM ends the shipped CREASTMT at STEP010 (ICE043A), so it never writes a statement. The day runs our padded variant of that step.
  The step says so (`authored`), and `s4_cycle_proofs.py` credits no job at or after an authored step, not even as assumed.
- The PDF is our own writer's, not the TXT2PDF exec's (register X88).
- FTPJCLS sends the made-up file its JCL names, not the statement (register X89).

So the case reads NOT proven with every step equal, and `equivalence.py run` exits 1.

## Operating jobs of CardDemo that are in no cycle

| Job | Why |
|---|---|
| CREASTMT | IBM ends it (ICE043A) before it writes anything; the business day above runs a padded variant, which credits nothing |
| TXT2PDF1 | prints CREASTMT's statement file, which the shipped job never writes; S3 (assumed) |
| READXREF, TRANCATG, DEFGDGD, ESDSRRDS | no online task writes what they read or reads what they write |
| TRANFILE | its one record is binary zeros: a task would compute on invalid digits |
| INTRDRJ1, INTRDRJ2, FTPJCLS | they move a test file CardDemo does not ship; no task touches it |
| CBEXPORT, CBIMPORT, DBPAUTP0, PRTCATBL | not at S3: IBM's compiler rejects the source of the first two, IBM publishes no layout for the third's output, and the fourth has no generated run |

## Next slices

- Take a typed field from an earlier step's records instead of a written id.
- The job case states the order of jobs and tasks; no schedule is read.
- S5 is as wide as S4 now, so more jobs at S5 means more jobs in a cycle: `$PY tests/tools/s_ladder.py next` lists what is open.
