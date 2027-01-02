# Progress

Generated from main at `c1cbff012` by `tests/tools/progress_report.py` (#5280); do not edit. Every
denominator is fixed and every number names its source below. A level is an evidence level, never a bare
claim of correctness: the oracle is GnuCOBOL plus IBM documentation, not z/OS.

## 1. Burned-estate ladder

Fixed denominator: the 158 programs of the 7 burned estates. Source: docs/language_status/evidence_report/<estate>/report.json (evidence_report.py, generated branch).

Reachable denominator: 156 programs (158 - 2). These programs stay in the fixed denominator and in the table; each is reported apart because its blocker is not a translator gap.

| Not reachable for a non-translator reason | Programs | Issue | Reason |
|---|---|---|---|
| source defect (source IBM rejects) | 2: `aws-mainframe-modernization-carddemo/app/cbl/CBEXPORT.cbl`, `aws-mainframe-modernization-carddemo/app/cbl/CBIMPORT.cbl` | #5866 | RECORD KEY names an item defined in WORKING-STORAGE, not in a record of the file; IBM requires it in a record description of that file (Enterprise COBOL Language Reference, RECORD KEY clause) |

Entries that no longer hold (the program is above L0): dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epsmpmt.cbl, zecs/Source/ZECS002.asm.

| Estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 | L2+ | L4+ | L5+ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 44 | 2 | 0 | 0 | 0 | 10 | 25 | 7 | 42 (95.5%) | 42 (95.5%) | 32 |
| `cics-async-api-credit-card-application-example` | 10 | 0 | 0 | 0 | 0 | 7 | 0 | 3 | 10 (100.0%) | 10 (100.0%) | 3 |
| `cics-banking-sample-application-cbsa` | 31 | 0 | 0 | 0 | 0 | 26 | 0 | 5 | 31 (100.0%) | 31 (100.0%) | 5 |
| `cics-genapp` | 31 | 0 | 0 | 0 | 0 | 31 | 0 | 0 | 31 (100.0%) | 31 (100.0%) | 0 |
| `dbb-mortgage-application` | 6 | 0 | 1 | 0 | 0 | 5 | 0 | 0 | 5 (83.3%) | 5 (83.3%) | 0 |
| `example-health-apis` | 29 | 0 | 0 | 0 | 2 | 27 | 0 | 0 | 29 (100.0%) | 27 (93.1%) | 0 |
| `zecs` | 7 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 7 (100.0%) | 7 (100.0%) | 0 |
| **Total** | 158 | 2 | 1 | 0 | 2 | 113 | 25 | 15 | 155 (98.1%) | 153 (96.8%) | 40 |

L0 inventoried, L1 translated whole, L2 executed equal, L3 every paragraph, L4 every net branch, L5 every
surviving mutant of a sample accounted for, L6 the same with every mutant run (`definition_of_done.md`).

Test estates, written to break the translator and so never in the denominator above:

| Test estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 |
|---|---|---|---|---|---|---|---|---|
| `cics-crucible` | 139 | 0 | 0 | 0 | 0 | 139 | 0 | 0 |

Open World level apps of estate-crucible: development estates for the L1-L4 ladder only (capped at L4: no det mutation, no L5; owner 2026-12-18, #11407). Written before translator support existed. All 62 programs now translate whole. Never in the denominator above.

| Open World level | App | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 | Whole |
|---|---|---|---|---|---|---|---|---|---|
| Batch Badlands | `BDLD` | 3 | 0 | 0 | 0 | 0 | 3 | n/a | n/a | 3 |
| Alternate Index Archipelago | `AIXA` | 17 | 0 | 0 | 0 | 0 | 17 | n/a | n/a | 17 |
| Warlords of the Message Seas | `MQSA` | 38 | 0 | 0 | 0 | 0 | 38 | n/a | n/a | 38 |
| The Hierarchy Keep | `HKEP` | 4 | 0 | 0 | 0 | 0 | 4 | n/a | n/a | 4 |

## System ladder (S0-S5)

Rated per JCL job (a second axis beside L0-L5). **S1 and up are counted over the operating jobs only**: a job
that runs business work or loads data. Build / setup jobs (compile, link, bind, CSD, allocation) and the jobs
the classification rule cannot read (unclassified) are shown in their own columns, never in the S bar
(`tests/tools/job_class.py`, #10208). **The rungs are cumulative** like L0-L5: a job is at S2 only if it is also
wired at S1 (owner ruling 2026-12-07). Source: S0: the estate's JCL jobs (estate_size.py jcl_jobs); S1: s1_wired.py (tests/fixtures/s1_wired.json, no_hole and flow_matches); S2: s2_job_proofs.py (tests/fixtures/s2_job_proofs.json, per JCL job: its steps and every step before them equal in a job case of tests/equivalence/jobs/*.json and unequal in none, intersected with the JCL census); S1-S5 count the operating jobs only (job_class.py, tests/fixtures/job_class.json) and are cumulative (S2 needs S1, S3 needs S2, S4 needs S3, S5 needs S4); S3: s3_job_proofs.py (tests/fixtures/s3_job_proofs.json, every step run through the generated job); S4: s4_cycle_proofs.py (tests/fixtures/s4_cycle_proofs.json, equal through its generated job in a cycle of batch jobs and online tasks that passed it data; one-way, batch to online only, for an estate with no batch job that reads online data, and labelled so); S5: the same record, a job in a cycle whose every Java step read what the Java step before it wrote.
`estate-crucible` is our own synthetic estate, its level apps BDLD only (#7065): written to be hard, not a customer's, and in no total.

| Estate | Jobs | Build | Unclassified | Operating (S bar total) | S0 | S1 (wired) | S1 detail, all jobs (no hole / flow) | S2 (chain) | S3 | S4 | S5 (all-Java cycle) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 55 | 17 | 0 | 38 | 0 | 3 | 46/55 no hole, 55/55 flow | 0 + 1 assumed | 9 + 2 assumed | 0 | 22 + 2 assumed |
| `cics-async-api-credit-card-application-example` | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 no hole, 0/0 flow | 0 | 0 | 0 | 0 |
| `cics-banking-sample-application-cbsa` | 46 | 44 | 0 | 2 | 0 | 0 | 2/46 no hole, 43/46 flow | 0 | 0 | 0 | 1 + 1 assumed |
| `cics-genapp` | 29 | 27 | 0 | 2 | 0 | 0 | 4/29 no hole, 29/29 flow | 0 | 0 | 0 | 1 + 1 assumed |
| `dbb-mortgage-application` | 3 | 3 | 0 | 0 | 0 | 0 | 0/3 no hole, 3/3 flow | 0 | 0 | 0 | 0 |
| `example-health-apis` | 8 | 6 | 0 | 2 | 0 | 0 | 3/8 no hole, 8/8 flow | 0 | 0 | 0 | 0 + 2 assumed |
| `zecs` | 10 | 10 | 0 | 0 | 0 | 0 | 0/10 no hole, 10/10 flow | 0 | 0 | 0 | 0 |
| `estate-crucible` | 17 | 0 | 2 | 15 | 0 | 0 | 15/17 no hole, 17/17 flow | 0 | 9 + 6 assumed | 0 | 0 |

Operating jobs no job case can prove, because a step runs an excluded program or one whose output layout is unpublished (still counted in the bar): `aws-mainframe-modernization-carddemo` CBEXPORT (`cbexport.cbl`: source defect (source IBM rejects), #5866); `aws-mainframe-modernization-carddemo` CBIMPORT (`cbimport.cbl`: source defect (source IBM rejects), #5866); `aws-mainframe-modernization-carddemo` DBPAUTP0 (`DFSURGU0`: IBM publishes no layout for its output, #10497).

S4 and S5 one-way (owner ruling 2026-12-24): the estate ships no batch job that reads what an online program wrote, so these jobs' data was followed from batch to an online task and not back: `cics-genapp` GENADB2, GENAVSAM; `example-health-apis` HCZMDB2.

Operating jobs with a job case that runs only on an assumption (never in the count of any S level itself, still counted in the bar): `aws-mainframe-modernization-carddemo` FTPJCLS (register X89, #10493, counted apart as assumed); `aws-mainframe-modernization-carddemo` PRTCATBL (register F4, #4890, counted apart as assumed); `aws-mainframe-modernization-carddemo` TRANEXTR (register F7, #10497, counted apart as assumed); `aws-mainframe-modernization-carddemo` TRANIDX (register F4, #10496); `aws-mainframe-modernization-carddemo` TXT2PDF1 (register X88, #11320, counted apart as assumed); `cics-banking-sample-application-cbsa` BTCHSQL (register Q11, #11322, counted apart as assumed); `cics-genapp` GENADB2 (register Q12, #11322, counted apart as assumed); `example-health-apis` HCZMDB2 (register Q12, #11322, counted apart as assumed); `estate-crucible` BDLDADD (register X99, #12139, counted apart as assumed); `estate-crucible` BDLDCHK (register X92, #12139, counted apart as assumed); `estate-crucible` BDLDPRCJ (register X99, #12139, counted apart as assumed); `estate-crucible` BDLDRST (register X99, #12139, counted apart as assumed); `estate-crucible` BDLDUT2 (register X93, #12139, counted apart as assumed); `estate-crucible` BDLDUT3 (register X97, #12139, counted apart as assumed).


Code we had never seen when we met it, never in the denominator above. L1 is measured from first contact; L2
only where an owner amendment allowed cases after it. The two are never one number. Blind draws: 1 of 17 made. Source: docs/language_status/estate_journey/journey.json, tests/cobol_mainframe/trials.json, docs/language_status/estate4_candidates.json (count only).

First try: the det port's first attempt at the frozen engine executed equal to the oracle on every scenario, of
the programs counted (trial.py); later engine fixes are counted apart and never as first try.

| Estate | Programs | L1 at first contact | L1 now | Accounted | L2 now (trial PRs to reach it) | First try |
|---|---|---|---|---|---|---|
| Census mock trial (#7709) | 39 | 8 / 40 | 13 / 39 | 37 / 39 | no cases (rule 2) | not measured |
| Blind estate 1 of 17: ibm/example-health-apis (#8073) | 29 | 0 / 29 | 28 / 29 | not measured | 28 / 29 (60) | 23 / 28 (82.1%), 28 equal after engine fixes, engine v2.12.0 |
## L5: what it rests on

L5 has no score bar: it needs every surviving mutant of the det port's sample accounted for, on current inputs.
*Ready* passes on its last measurement and waits for a refresh, so it is not L5. *Raw* is mutants caught of those
judged; *sample* is mutants judged of those the program has. Claims are the reviewed survivor statements. *L5+* counts
L6 too. *Old rule* is an L5 from the older, flat sample: it waits for one that takes 10% of every method (evidence
policy section 14).

| Estate | Programs | Measured | L5+ | Old rule | L6 | Ready | Raw caught | Sample | Equivalent | Unreachable |
|---|---|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 44 | 42 | 32 | 20 | 7 | 0 | 53.6% (9217 of 17195) | 19.8% (17666 of 89352) | 8165 | 768 |
| `cics-async-api-credit-card-application-example` | 10 | 10 | 3 | 0 | 3 | 0 | 64.6% (3432 of 5312) | 100.0% (5342 of 5342) | 1235 | 117 |
| `cics-banking-sample-application-cbsa` | 31 | 23 | 5 | 0 | 5 | 0 | 41.9% (3341 of 7971) | 17.4% (8190 of 47096) | 3371 | 879 |
| `cics-genapp` | 31 | 11 | 0 | 0 | 0 | 0 | 26.2% (2640 of 10073) | 100.0% (10234 of 10234) | 2125 | 4 |
| `dbb-mortgage-application` | 6 | 2 | 0 | 0 | 0 | 0 | 71.4% (404 of 566) | 99.5% (574 of 577) | 41 | 10 |
| `example-health-apis` | 29 | 0 | 0 | 0 | 0 | 0 | not measured | not measured | 0 | 0 |
| `zecs` | 7 | 4 | 0 | 0 | 0 | 0 | 46.6% (1199 of 2573) | 96.3% (2647 of 2749) | 989 | 342 |
| **Total** | 158 | 92 | 40 | 20 | 15 | 0 | 46.3% (20233 of 43690) | 28.7% (44653 of 155350) | 15926 | 2120 |
| `cics-crucible` (test estate, not in the total) | 139 | 69 | 0 | 0 | 0 | 0 | 36.6% (7062 of 19271) | 57.0% (19608 of 34420) | 9031 | 559 |

## Capability ledger

Counted from the code by `capability_ledger.py`. A blank denominator means no honest list exists to count against.
*Match* means IBM's documentation.

| Group | Capability | State | Count | What exists |
|---|---|---|---|---|
| COBOL language | Statements and data | Partial | 62 of 117 rules match IBM | statements, numerics, editing, functions, files |
| COBOL language | Runtime spec tables | Works | no denominator | 8 tables, 71 rules, 167 test vectors, 162 matrix cells (part of the rules above: depth, not extra rules) |
| COBOL language | Copybook search | Works | no denominator | 17 member layouts the engine and translator both resolve (extensionless and program-extension members, lowercase, nested COPY, OF library, deep directories) |
| COBOL language | JSON GENERATE / PARSE | Partial | no denominator | translated from IBM's text; GnuCOBOL has no JSON, so no oracle backs it (register X77: ASSUMED) |
| COBOL language | OS/VS BLL & dynamic CALL | Works | no denominator | BLL cells & SERVICE RELOAD (Era 1) lowered to pointers; dynamic CALL identifier |
| COBOL language | Idiomatic Java & Spring | Partial | no denominator | structured control flow, typed REDEFINES views, Spring PortsFactory beans, contract schema v21 |
| Code pages and national text | EBCDIC code pages | Works | 20 of 20 in the Java too | 15 single-byte national pages, 5 double-byte (US, European, Arabic, Hebrew, Greek, Turkish; Japanese, Chinese, Korean) |
| Code pages and national text | Cultural dialects | Works | no denominator | 10 source dialects in 7 EBCDIC pages (comma decimal point, pound / euro / rupee signs, lakh grouping, rounding, Lilian dates; 0 failing cells (Cultural Gauntlet)) |
| Code pages and national text | Multicultural test estate | Works | 15 of 15 traps read right | members as raw exported mainframe bytes (EBCDIC incl. Arabic and Japanese DBCS, Shift-JIS, UTF-8 with and without BOM) |
| CICS | Commands the estates use | Partial | 60 of 68 modelled on both runtimes | programs in the burned estates |
| CICS | All CICS commands | Partial | 108 of 257 modelled; the rest refused by name | every command IBM's reference lists |
| CICS | Command options | Partial | 1000 of 1169 accepted | 169 refused by name |
| CICS | Macro resource tables | Reads only | no denominator | FCT, PCT, PPT, DCT, TST, SIT, SRT, JCT, TCT, MCT, PLT, DSNCRCT (12 tables read into the resource map; not run) |
| Data and messaging | Db2 embedded SQL | Partial | 12 of 14 rules match IBM | 8 verbs refused by name (18 more IBM statement keywords, beyond the modelled ones, each refused by name, never dropped) |
| Data and messaging | LE callable services | Partial | 13 of 24 rules match IBM | date, time and condition services |
| Data and messaging | VSAM KSDS | Works | no denominator | keyed read, write and browse, in 24 equivalence cases |
| Data and messaging | VSAM alternate index | Partial | no denominator | keyed access through a path; IDCAMS DEFINE ALTERNATEINDEX, PATH & BLDINDEX |
| Data and messaging | VSAM ESDS | Partial | no denominator | browse by relative byte address under CICS; IDCAMS DEFINE NONINDEXED & REPRO |
| Data and messaging | VSAM RRDS | Refused | no denominator | relative record access under CICS (CICS RRN refused by name; IDCAMS DEFINE NUMBERED & REPRO modelled for batch (register F6)) |
| Data and messaging | IBM MQ | Partial | 24 of 25 calls modelled | CICS and batch calls (19 stand-in copybooks); 0 of 18 rules match IBM |
| Data and messaging | IMS DL/I & TM | Partial | 3 of 18 rules match IBM | batch CBLTDLI / CEETDLI, CICS EXEC DLI, IMS TM slice 1 (I/O & TP PCBs) |
| Batch | DFSORT | Partial | no denominator | SORT, MERGE, COPY, INCLUDE, OMIT, INREC, SUM, OUTREC (EDIT), SYMNAMES; 4 key formats (14 sort equivalence cases) |
| Batch | IDCAMS | Partial | 6 of 7 rules match IBM | REPRO, DELETE, DEFINE, SET, IF, BLDINDEX, ALTER, LISTCAT, PRINT (KSDS/ESDS/RRDS/AIX/PATH/GDG); other commands refused |
| Batch | IEBGENER, IEFBR14 | Partial | no denominator | plain copies (IEBGENER / ICEGENER, in-stream DD *) and DISP create / delete (IEFBR14) |
| Batch | TSO batch (IKJEFT01) | Partial | no denominator | DSN SYSTEM / RUN PROGRAM / PARMS / END; other subcommands refused by name |
| Batch | Db2 unload (DSNTIAUL) | Partial | 3 of 6 rules match IBM | PARMS('SQL') SELECT unload to SYSRECnn; other modes refused by name |
| Batch | IMS batch region (DFSRRC00) | Partial | no denominator | DLI, DBB and BMP region controller (DBRC=N); other options refused by name |
| Batch | JCL step flow | Works | 184 of 184 IBM-written scenarios | run or bypass per step (COND), CardDemo's 8 COND jobs: 34 of 34 answers (answers written from IBM's manuals before the evaluator ran; plus 56 ASSUMED scenarios (a stated assumption, not IBM text), 56 reproduced) |
| Batch | JCL on MVS 3.8J (tier 2) | Partial | 102 of 104 scenarios agreeing on the box | dataflow/scenarios.json: 6 of 6 agree (file has 7); fixture/scenarios.json: 8 of 8 agree (file has 14); gdg/scenarios.json: 18 of 20 agree (file has 67); proc/scenarios.json: 15 of 15 agree (file has 46); restart/scenarios.json: 21 of 21 agree (file has 25); carddemo/scenarios.json: 34 of 34 agree (file has 34); 170 scenarios in 12 answer files not run on the box (not checked on 3.8J: IF / THEN / ELSE, JCLLIB, INCLUDE, SET, modern DFSORT / ICETOOL, Enterprise COBOL, CICS) |
| Batch | JCL in the real codebases | Partial | 8 of 20 COND jobs answer-checked | 151 jobs read in 222 JCL members; 20 depend on COND / IF (sizes recorded from the pinned corpora (estate_size.py)) |
| Batch | JCL job execution | Partial | no denominator | 84 multi-step job cases (16 forged from JCL) (Spring Batch jobs generated from JCL (S1) and checked in multi-step job cases (S2)) |
| Other languages | HLASM assembler | Partial | no denominator | 96 opcodes, the zECS subset |
| Other languages | BMS maps | Works | no denominator | SEND MAP, RECEIVE MAP |
| Other languages | PL/I | Nothing | no denominator | scanned, never translated (no translator code) |

z/OS: 0 of 240 rules measured. Register of named limits: 189 entries, 75 refuse by name.

## 2. Components

| Component | Measure | Denominator | Source |
|---|---|---|---|
| Translator | 156 programs translated whole | 158 burned programs | docs/language_status/evidence_report/<estate>/report.json (evidence_report.py, generated branch) |
| CICS commands | 60 modelled on both runtimes | 68 commands a burned program uses (7 unlisted or unparsed forms, counted as not modelled) | docs/language_status/cics_spec_status.json (cics_spec_status.py) |
| COBOL runtime rules | 107 MATCHED, 29 DIFFERS, 90 ASSUMED, 14 REFUSED; 0 measured on z/OS | 240 rules | docs/language_status/cobolrt_rules.json |
| Mutation, hand ports (not the translator) | 3573 killed = 86.8% adjusted (68.3% raw) | 4115 adjusted, 5232 raw mutants over 59 ports | docs/language_status/mutation_scores.json |
| CICS crucible | 132 programs, 315 scenarios | pinned at `v0.19.0 (d0e7ebe9)` | tests/cics_crucible/coverage.json |
| Estate crucible | 176 of 178 horrors pass | pinned at `v0.13.0` | tests/estate_crucible/baseline.json |

CICS commands not modelled on both runtimes: `(unlisted) ASKTIME NOHANDLE`, `(unlisted) GET`, `(unlisted) INQUIRE`, `(unlisted) INQUIRE URIMAP`, `(unlisted) SET`, `(unlisted) SYNCPOINT NOHANDLE`, `(unparsed)`, `SOAPFAULT CREATE`.

Frontier context, not the denominator above: the whole CICS spec has 257 entries, 108 full, 0 engine-only and 149 refused by name.

## 3. Eras

Source: tests/fixtures/feature_inventory/<estate>.json (era_tags.py). Programs per era, with how many are at L2+ and L4+.

| Era | Programs | L2+ | L4+ |
|---|---|---|---|
| 0 | 0 | 0 | 0 |
| 1 | 11 | 11 | 11 |
| 2 | 94 | 94 | 94 |
| 3 | 16 | 14 | 14 |
| 4 | 24 | 23 | 21 |
| untagged | 13 | 13 | 13 |

## 4. Core burn-down

Source: GitHub issues by scope:* label (progress_issues_cache.json), as of 2027-01-02T13:14:10Z.

- `scope:core`: 58 open, 315 closed.
- Milestone 28: 0 open, 57 closed.
- Last 7 days: 54 opened, 10 closed, net -44 closed.
- ETA (open / net closure rate): **not converging**.

## 5. Gap Atlas

Frontier issues are discoveries, not debt: the sweeps keep finding siblings, and each one is a new entry.

- `scope:frontier`: 17 found in the last 7 days, 270 in total (79 open, 191 closed).
- Milestone 30 (Gap Atlas): 39 issues.
- `scope:sweep`: 24 open, 149 closed.
- `scope:infra`: 31 open, 611 closed.
