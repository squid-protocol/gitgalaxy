# Progress

Generated from main at `d0dd47869` by `tests/tools/progress_report.py` (#5280); do not edit. Every
denominator is fixed and every number names its source below. A level is an evidence level, never a bare
claim of correctness: the oracle is GnuCOBOL plus IBM documentation, not z/OS.

## 1. Burned-estate ladder

Fixed denominator: the 158 programs of the 7 burned estates. Source: docs/language_status/evidence_report/<estate>/report.json (evidence_report.py, generated branch).

Reachable denominator: 154 programs (158 - 2 - 1 - 1). These programs stay in the fixed denominator and in the table; each is reported apart because its blocker is not a translator gap.

| Not reachable for a non-translator reason | Programs | Issue | Reason |
|---|---|---|---|
| source defect (source IBM rejects) | 2: `aws-mainframe-modernization-carddemo/app/cbl/CBEXPORT.cbl`, `aws-mainframe-modernization-carddemo/app/cbl/CBIMPORT.cbl` | #5866 | RECORD KEY names an item defined in WORKING-STORAGE, not in a record of the file; IBM requires it in a record description of that file (Enterprise COBOL Language Reference, RECORD KEY clause) |
| refused by design (owner ruling: outside what the port proves) | 1: `dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl` | #5106 | its 7 holes are Language Environment condition handling (CEEHDLR / CEEHDLU and the CEE3SRP recovery point, refused by the owner's 2026-10-21 ruling) and CICS web services (SOAPFAULT CREATE), which no oracle backs, plus procedure pointers (SET TO ENTRY) and national / DBCS text, breadth work no ladder program needs (#5042, #4664); owner ruling 2026-11-03: no model built on assumptions alone, the program stays at L0 |
| clone defect (a member the published repository does not hold) | 1: `example-health-apis/HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCP1BU01.cbl` | #8073 | its COPY member LGCMAREA is not in the published repository: a plain case-insensitive file search of the pinned clone, any extension, finds no member (docs/language_status/blind1_remeasure.md), so no compiler can build it as published; out of scope since trial-001 started (tests/cobol_mainframe/trials.json) |

Entries that no longer hold (the program is above L0): dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epsmpmt.cbl, zecs/Source/ZECS002.asm.

| Estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L2+ | L4+ | L5 |
|---|---|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 44 | 2 | 0 | 0 | 0 | 36 | 6 | 42 (95.5%) | 42 (95.5%) | 6 |
| `cics-async-api-credit-card-application-example` | 10 | 0 | 0 | 0 | 0 | 3 | 7 | 10 (100.0%) | 10 (100.0%) | 7 |
| `cics-banking-sample-application-cbsa` | 31 | 0 | 0 | 0 | 0 | 19 | 12 | 31 (100.0%) | 31 (100.0%) | 12 |
| `cics-genapp` | 31 | 0 | 0 | 0 | 0 | 31 | 0 | 31 (100.0%) | 31 (100.0%) | 0 |
| `dbb-mortgage-application` | 6 | 1 | 0 | 0 | 0 | 5 | 0 | 5 (83.3%) | 5 (83.3%) | 0 |
| `example-health-apis` | 29 | 1 | 0 | 0 | 3 | 25 | 0 | 28 (96.6%) | 25 (86.2%) | 0 |
| `zecs` | 7 | 0 | 0 | 0 | 0 | 3 | 4 | 7 (100.0%) | 7 (100.0%) | 4 |
| **Total** | 158 | 4 | 0 | 0 | 3 | 122 | 29 | 154 (97.5%) | 151 (95.6%) | 29 |

L0 inventoried, L1 translated whole, L2 executed equal, L3 every paragraph, L4 every net branch, L5 every
surviving translator mutant accounted for (`definition_of_done.md`).

Test estates, written to break the translator and so never in the denominator above:

| Test estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|
| `cics-crucible` | 139 | 3 | 51 | 0 | 0 | 72 | 13 |

## System ladder (S0-S4)

Rated per JCL job (a second axis beside L0-L5). **S1 and up are counted over the operating jobs only**: a job
that runs business work or loads data. Build / setup jobs (compile, link, bind, CSD, allocation) and the jobs
the classification rule cannot read (unclassified) are shown in their own columns, never in the S bar
(`tests/tools/job_class.py`, #10208). **The rungs are cumulative** like L0-L5: a job is at S2 only if it is also
wired at S1 (owner ruling 2026-12-07). Source: S0: the estate's JCL jobs (estate_size.py jcl_jobs); S1: s1_wired.py (tests/fixtures/s1_wired.json, no_hole and flow_matches); S2: s2_job_proofs.py (tests/fixtures/s2_job_proofs.json, per JCL job: its steps and every step before them equal in a job case of tests/equivalence/jobs/*.json and unequal in none, intersected with the JCL census); S1-S4 count the operating jobs only (job_class.py, tests/fixtures/job_class.json) and are cumulative (S2 needs S1); S3 and S4 are not measured yet (#8888).

| Estate | Jobs | Build | Unclassified | Operating (S bar total) | S0 | S1 (wired) | S1 detail, all jobs (no hole / flow) | S2 (chain) | S3 | S4 |
|---|---|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 55 | 13 | 5 | 37 | 2 | 4 | 43/55 no hole, 55/55 flow | 31 | not measured | not measured |
| `cics-async-api-credit-card-application-example` | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 no hole, 0/0 flow | 0 | not measured | not measured |
| `cics-banking-sample-application-cbsa` | 46 | 39 | 5 | 2 | 2 | 0 | 0/46 no hole, 41/46 flow | 0 | not measured | not measured |
| `cics-genapp` | 29 | 20 | 7 | 2 | 2 | 0 | 0/29 no hole, 29/29 flow | 0 | not measured | not measured |
| `dbb-mortgage-application` | 3 | 1 | 2 | 0 | 0 | 0 | 0/3 no hole, 3/3 flow | 0 | not measured | not measured |
| `example-health-apis` | 8 | 6 | 0 | 2 | 2 | 0 | 0/8 no hole, 8/8 flow | 0 | not measured | not measured |
| `zecs` | 10 | 7 | 3 | 0 | 0 | 0 | 0/10 no hole, 10/10 flow | 0 | not measured | not measured |

Operating jobs no job case can prove, because a step runs an excluded program or one whose output layout is unpublished (still counted in the bar): `aws-mainframe-modernization-carddemo` CBEXPORT (`cbexport.cbl`: source defect (source IBM rejects), #5866); `aws-mainframe-modernization-carddemo` CBIMPORT (`cbimport.cbl`: source defect (source IBM rejects), #5866); `aws-mainframe-modernization-carddemo` DBPAUTP0 (`DFSURGU0`: IBM publishes no layout for its output, #10497); `aws-mainframe-modernization-carddemo` FTPJCLS (`FTP`: no oracle runs its remote server, #10493).

Operating jobs with a job case that runs only on an assumption (no S2 credit, still counted in the bar): `aws-mainframe-modernization-carddemo` PRTCATBL (register F4, #4890); `aws-mainframe-modernization-carddemo` TRANEXTR (register F7, #10497); `aws-mainframe-modernization-carddemo` TRANIDX (register F4, #10496).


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
judged; *sample* is mutants judged of those the program has. Claims are the reviewed survivor statements.

| Estate | Programs | Measured | L5 | Ready | Raw caught | Sample | Equivalent | Unreachable |
|---|---|---|---|---|---|---|---|---|
| `aws-mainframe-modernization-carddemo` | 44 | 25 | 6 | 0 | 52.8% (5933 of 11247) | 40.5% (11671 of 28803) | 2212 | 208 |
| `cics-async-api-credit-card-application-example` | 10 | 10 | 7 | 0 | 71.7% (3282 of 4575) | 100.0% (4605 of 4605) | 787 | 69 |
| `cics-banking-sample-application-cbsa` | 31 | 23 | 12 | 0 | 42.8% (3430 of 8010) | 17.7% (8251 of 46743) | 3328 | 863 |
| `cics-genapp` | 31 | 11 | 0 | 0 | 26.9% (2468 of 9172) | 100.0% (9285 of 9285) | 1014 | 0 |
| `dbb-mortgage-application` | 6 | 2 | 0 | 0 | 53.5% (303 of 566) | 100.0% (574 of 574) | 6 | 0 |
| `example-health-apis` | 29 | 0 | 0 | 0 | not measured | not measured | 0 | 0 |
| `zecs` | 7 | 4 | 4 | 0 | 52.2% (1109 of 2124) | 100.0% (2202 of 2202) | 859 | 325 |
| **Total** | 158 | 75 | 29 | 0 | 46.3% (16525 of 35694) | 39.7% (36588 of 92212) | 8206 | 1465 |
| `cics-crucible` (test estate, not in the total) | 139 | 69 | 13 | 0 | 31.8% (6265 of 19686) | 60.6% (19888 of 32796) | 4427 | 365 |

## Capability ledger

Counted from the code by `capability_ledger.py`. A blank denominator means no honest list exists to count against.
*Match* means IBM's documentation.

| Group | Capability | State | Count | What exists |
|---|---|---|---|---|
| COBOL language | Statements and data | Partial | 62 of 113 rules match IBM | statements, numerics, editing, functions, files |
| COBOL language | Runtime spec tables | Works | no denominator | 8 tables, 71 rules, 153 test vectors, 162 matrix cells (part of the rules above: depth, not extra rules) |
| COBOL language | Copybook search | Works | no denominator | 17 member layouts the engine and translator both resolve (extensionless and program-extension members, lowercase, nested COPY, OF library, deep directories) |
| COBOL language | JSON GENERATE / PARSE | Partial | no denominator | translated from IBM's text; GnuCOBOL has no JSON, so no oracle backs it (register X77: ASSUMED) |
| COBOL language | OS/VS BLL & dynamic CALL | Works | no denominator | BLL cells & SERVICE RELOAD (Era 1) lowered to pointers; dynamic CALL identifier |
| COBOL language | Idiomatic Java & Spring | Partial | no denominator | structured control flow, typed REDEFINES views, Spring PortsFactory beans, contract schema v8 |
| Code pages and national text | EBCDIC code pages | Works | 20 of 20 in the Java too | 15 single-byte national pages, 5 double-byte (US, European, Arabic, Hebrew, Greek, Turkish; Japanese, Chinese, Korean) |
| Code pages and national text | Cultural dialects | Works | no denominator | 10 source dialects in 7 EBCDIC pages (comma decimal point, pound / euro / rupee signs, lakh grouping, rounding, Lilian dates; 0 failing cells (Cultural Gauntlet)) |
| Code pages and national text | Multicultural test estate | Works | 15 of 15 traps read right | members as raw exported mainframe bytes (EBCDIC incl. Arabic and Japanese DBCS, Shift-JIS, UTF-8 with and without BOM) |
| CICS | Commands the estates use | Partial | 60 of 68 modelled on both runtimes | programs in the burned estates |
| CICS | All CICS commands | Partial | 108 of 257 modelled; the rest refused by name | every command IBM's reference lists |
| CICS | Command options | Partial | 1000 of 1169 accepted | 169 refused by name |
| CICS | Macro resource tables | Reads only | no denominator | FCT, PCT, PPT, DCT, TST, SIT, SRT, JCT, TCT, MCT, PLT, DSNCRCT (12 tables read into the resource map; not run) |
| Data and messaging | Db2 embedded SQL | Partial | 12 of 14 rules match IBM | 8 verbs refused by name (18 more IBM statement keywords, beyond the modelled ones, each refused by name, never dropped) |
| Data and messaging | LE callable services | Partial | 13 of 22 rules match IBM | date, time and condition services |
| Data and messaging | VSAM KSDS | Works | no denominator | keyed read, write and browse, in 16 equivalence cases |
| Data and messaging | VSAM alternate index | Partial | no denominator | keyed access through a path; IDCAMS DEFINE ALTERNATEINDEX, PATH & BLDINDEX |
| Data and messaging | VSAM ESDS | Partial | no denominator | browse by relative byte address under CICS; IDCAMS DEFINE NONINDEXED & REPRO |
| Data and messaging | VSAM RRDS | Refused | no denominator | relative record access under CICS (CICS RRN refused by name; IDCAMS DEFINE NUMBERED & REPRO modelled for batch (register F6)) |
| Data and messaging | IBM MQ | Partial | 11 of 25 calls modelled | CICS and batch calls (19 stand-in copybooks); 0 of 8 rules match IBM |
| Data and messaging | IMS DL/I & TM | Partial | 3 of 17 rules match IBM | batch CBLTDLI / CEETDLI, CICS EXEC DLI, IMS TM slice 1 (I/O & TP PCBs) |
| Batch | DFSORT | Partial | no denominator | SORT, MERGE, COPY, INCLUDE, OMIT, INREC, SUM, OUTREC (EDIT), SYMNAMES; 4 key formats (6 sort equivalence cases) |
| Batch | IDCAMS | Works | 6 of 6 rules match IBM | REPRO, DELETE, DEFINE, SET, IF, BLDINDEX (KSDS/ESDS/RRDS/AIX/PATH/GDG); other commands refused |
| Batch | IEBGENER, IEFBR14 | Partial | no denominator | plain copies (IEBGENER / ICEGENER, in-stream DD *) and DISP create / delete (IEFBR14) |
| Batch | TSO batch (IKJEFT01) | Partial | no denominator | DSN SYSTEM / RUN PROGRAM / PARMS / END; other subcommands refused by name |
| Batch | Db2 unload (DSNTIAUL) | Partial | 1 of 2 rules match IBM | PARMS('SQL') SELECT unload to SYSRECnn; other modes refused by name |
| Batch | IMS batch region (DFSRRC00) | Partial | no denominator | DLI, DBB and BMP region controller (DBRC=N); other options refused by name |
| Batch | JCL step flow | Works | 184 of 184 IBM-written scenarios | run or bypass per step (COND), CardDemo's 8 COND jobs: 34 of 34 answers (answers written from IBM's manuals before the evaluator ran; plus 56 ASSUMED scenarios (a stated assumption, not IBM text), 56 reproduced) |
| Batch | JCL on MVS 3.8J (tier 2) | Partial | 102 of 104 scenarios agreeing on the box | dataflow/scenarios.json: 6 of 6 agree (file has 7); fixture/scenarios.json: 8 of 8 agree (file has 14); gdg/scenarios.json: 18 of 20 agree (file has 67); proc/scenarios.json: 15 of 15 agree (file has 46); restart/scenarios.json: 21 of 21 agree (file has 25); carddemo/scenarios.json: 34 of 34 agree (file has 34); 170 scenarios in 12 answer files not run on the box (not checked on 3.8J: IF / THEN / ELSE, JCLLIB, INCLUDE, SET, modern DFSORT / ICETOOL, Enterprise COBOL, CICS) |
| Batch | JCL in the real codebases | Partial | 8 of 20 COND jobs answer-checked | 151 jobs read in 222 JCL members; 20 depend on COND / IF (sizes recorded from the pinned corpora (estate_size.py)) |
| Batch | JCL job execution | Partial | no denominator | 38 multi-step job cases (3 forged from JCL) (Spring Batch jobs generated from JCL (S1) and checked in multi-step job cases (S2)) |
| Other languages | HLASM assembler | Partial | no denominator | 21 opcodes, the zECS subset |
| Other languages | BMS maps | Works | no denominator | SEND MAP, RECEIVE MAP |
| Other languages | PL/I | Nothing | no denominator | scanned, never translated (no translator code) |

z/OS: 0 of 211 rules measured. Register of named limits: 163 entries, 74 refuse by name.

## 2. Components

| Component | Measure | Denominator | Source |
|---|---|---|---|
| Translator | 154 programs translated whole | 158 burned programs | docs/language_status/evidence_report/<estate>/report.json (evidence_report.py, generated branch) |
| CICS commands | 60 modelled on both runtimes | 68 commands a burned program uses (7 unlisted or unparsed forms, counted as not modelled) | docs/language_status/cics_spec_status.json (cics_spec_status.py) |
| COBOL runtime rules | 105 MATCHED, 29 DIFFERS, 63 ASSUMED, 14 REFUSED; 0 measured on z/OS | 211 rules | docs/language_status/cobolrt_rules.json |
| Mutation, hand ports (not the translator) | 3559 killed = 86.8% adjusted (68.0% raw) | 4100 adjusted, 5232 raw mutants over 59 ports | docs/language_status/mutation_scores.json |
| CICS crucible | 127 programs, 309 scenarios | pinned at `v0.19.0 (d0e7ebe9)` | tests/cics_crucible/coverage.json |
| Estate crucible | 142 of 144 horrors pass | pinned at `v0.11.0` | tests/estate_crucible/baseline.json |

CICS commands not modelled on both runtimes: `(unlisted) ASKTIME NOHANDLE`, `(unlisted) GET`, `(unlisted) INQUIRE`, `(unlisted) INQUIRE URIMAP`, `(unlisted) SET`, `(unlisted) SYNCPOINT NOHANDLE`, `(unparsed)`, `SOAPFAULT CREATE`.

Frontier context, not the denominator above: the whole CICS spec has 257 entries, 108 full, 0 engine-only and 149 refused by name.

## 3. Eras

Source: tests/fixtures/feature_inventory/<estate>.json (era_tags.py). Programs per era, with how many are at L2+ and L4+.

| Era | Programs | L2+ | L4+ |
|---|---|---|---|
| 0 | 0 | 0 | 0 |
| 1 | 11 | 11 | 11 |
| 2 | 94 | 93 | 93 |
| 3 | 16 | 14 | 14 |
| 4 | 24 | 23 | 20 |
| untagged | 13 | 13 | 13 |

## 4. Core burn-down

Source: GitHub issues by scope:* label (progress_issues_cache.json), as of 2026-12-16T18:38:22Z.

- `scope:core`: 20 open, 282 closed.
- Milestone 28: 0 open, 51 closed.
- Last 7 days: 10 opened, 3 closed, net -7 closed.
- ETA (open / net closure rate): **not converging**.

## 5. Gap Atlas

Frontier issues are discoveries, not debt: the sweeps keep finding siblings, and each one is a new entry.

- `scope:frontier`: 1 found in the last 7 days, 237 in total (75 open, 162 closed).
- Milestone 30 (Gap Atlas): 39 issues.
- `scope:sweep`: 13 open, 128 closed.
- `scope:infra`: 46 open, 577 closed.
