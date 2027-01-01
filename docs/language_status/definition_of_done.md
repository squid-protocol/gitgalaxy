---
description: "Charter (#4722): what 'done' means for a COBOL/CICS/Db2 migration here -- scope, acceptable outcomes per program, done per estate, and what 'supported' means."
---
# Definition of done: what a finished migration means here (#4722)

> Each statement describes what the repository does today, with the page that holds the detail. Part of the readiness-scanner epic (#4721);
> the scanner (#4723-#4725) and the [evidence report](evidence_report/README.md) measure against this page.

## 1. Scope

**In scope:** COBOL programs, with the CICS commands and Db2 SQL they use, and batch file I/O, on IBM z/OS, under
the compile and runtime options recorded for each estate (`tests/equivalence/estate_options/<estate>.json`, #4704).
The COBOL `SORT` / `MERGE` verbs are translated. JCL **utility steps**: a DFSORT SORT / MERGE / COPY subset, IEBGENER with an empty SYSIN and an IDCAMS REPRO copy are
run in the oracle; every other utility step or command is refused by name, in the harness and in the generated job
([register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md) F4).

**Out of scope or parked** (state of 2026-10-09; recheck before quoting):

- Other languages (PL/I, HLASM, REXX, JCL, BMS, Easytrieve): epic #4515 (open). One assembler routine is translated and proven (register A1), as a case, not a capability.
- IDMS DML (refused by name, support is #4532).
- IMS / DL/I is partly in scope (#4893): batch `CALL 'CBLTDLI'` under `ENTRY 'DLITCBL'` and `EXEC DLI` (SCHD PSB, TERM, GU, GN, GNP, ISRT, REPL, DLET) translate and are proven against a *stated* database on a modelled runtime, not a live IMS system ([det_port_design.md](det_port_design.md) "IMS DL/I"). Still refused by name: IMS TM (MPP / BMP programs, the I/O PCB, MFS), command codes and boolean SSAs, `AIBTDLI` / `CEETDLI`, HDAM order, secondary indexes, logical relationships, load mode, and a GSAM PCB that reads.
- MQ from a CICS program (`MQOPEN` / `MQGET` / `MQPUT` / `MQPUT1` / `MQCLOSE`, #4892) translates on a modelled runtime; anything else is a named hole.
- `EXEC CICS WEB` family (#4767) and `DOCUMENT` (#4769): open, not modelled.
- National / DBCS data (`USAGE NATIONAL`, `PIC N`, DBCS literals): #4272, open. Refused by name.
- `COMP-1` / `COMP-2` are modelled as IBM hexadecimal floating point (register C6) but what the oracle cannot decide is refused; `INTDATE(LILIAN)` is refused and `ARITH(EXTEND)` stops by name past a 30-digit intermediate (C5).
- Not measured at all by the evidence report: data migration, JCL streams, interfaces, performance, security, cutover (#4514). "Done" in this charter is about **program behaviour**, not the whole migration.

## 2. Per program: the acceptable outcomes

Exactly one of:

1. **Translated and shown equal to a stated level** (below). The level is reported with its numbers, never a bare "OK".
2. **Refused by name, with a reason the customer agrees to.** The translator stops on the construct and says which; the program is listed, not hidden. Refusal families today: IDMS; national / DBCS text; source defects (for example text past column 72, a missing period); a file that is not COBOL; COPY members not in the estate (vendor copybooks) or a COPY of a program member; CICS and Db2 options IBM leaves undefined (register status REFUSED: X5, X13-X30, Q4, Q5); macro-level CICS programs (DFHxx TYPE= macro calls, CSA / TCA addressing) and CICS Assembler programs ([register X55](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md), #5121); COBOL features the det port does not model (float edge cases, SORT of a table, `CALL identifier` with names the source does not fix, ENTRY). See the "refusals kept deliberately" table in [det_port_design.md](det_port_design.md).
3. **Never:** a program translated without proof, or with a construct silently guessed. A construct that cannot be translated is a *hole* by name; a hole keeps the program below L1.
   **Owner decision (2026-10-11, #4803):** a program is not proven while any program it LINKs or CALLs (transitively) has a hole, even when no scenario reaches that hole -- "proven" must not depend on which scenarios were written. A case's `programs` (LINK targets) and `subprograms` (CALLed programs) are det-translated with it, and their holes count for the case (`proof_sweep.port_proved`); the case stays in `det_sweep_baseline.json` with the callee named, at L1, until the callee's holes are closed. A program the port CALLs that the case does not list (and the runtime does not model) counts as a called hole too: the Java side would run the generator's empty stub.

**Levels** (cumulative; `tests/tools/evidence_report.py`, see any report's "How to read this report"):

| level | in one line |
|---|---|
| L0 inventoried | the program is in the estate's survey; nothing more is claimed |
| L1 translated whole | the translator leaves no hole and does not refuse it |
| L2 executed equivalent | a case runs it and the Java port is equal to the COBOL oracle on every scenario of that case |
| L3 paragraph coverage | L2, and the scenarios execute at least the report's bar of its live paragraphs |
| L4 branch coverage | L3, and at least the bar of branch outcomes, net of reviewed infeasible outcomes the program lists |
| L5 mutants accounted for, sampled | L4, and every surviving mutant of a random sample of the port's mutants is accounted for |
| L6 all mutants accounted for | L4, and every mutant of the port was run and every survivor is accounted for |

A level marked `*` is **stale**: last measured against an earlier harness or oracle, not re-checked. It is not a regression and it is not current.

**Decided:** the default promise is **L3** for online (CICS) programs and **L4** for programs the customer marks critical. L2 ships only with explicit customer agreement; L5 on request.

**L5 and L6 (owner 2026-12-31):** the L5 sample follows the code: 10% of the mutants of every method, at least 5, all of them in
a smaller one. L6 is every mutant. A report names the sample beside the level (`L5, 2,304 of 14,088`). An L5 from the older, flat
sample keeps its level, marked "old rule", until it is re-measured. The rule is in `.claude/rules/mainframe-evidence-policy.md`,
section 14.

**System levels** (owner decision 2026-11-21, #8888): a second ladder beside L0-L5, per batch job or online flow, never
nested in it. A program can be L4 inside a job whose hand-offs break, and a job's chain can be proven while its steps
are at L2, so neither ladder implies the other. An estate's S level is the share of its jobs (and flows) at each level.

| level | in one line |
|---|---|
| S0 inventoried | the JCL job or transaction flow is in the estate's survey |
| S1 wired | its generated Spring Batch job / CICS flow leaves no hole, and its step flow matches the IBM-manual answers |
| S2 chain proven, hand-wired | its steps run as a chain on both sides with every hand-off carried (sequential, VSAM, GDG), every step's outputs and condition codes equal; the wiring is the job case's (`tests/equivalence/jobs`, #4268) |
| S3 chain proven from the JCL | S2, with the wiring read from the JCL by the generated job |
| S4 cycle proven | an operating cycle (the nightly batch and the online transactions over the same data) proven as one run |
| S5 all-Java cycle proven | an S4 cycle in which every Java step reads what the Java step before it wrote |

The oracle is the same as for L2+ (GnuCOBOL plus the stubs and models, Db2 for Linux), not z/OS. S1 is recorded by
`tests/tools/s1_wired.py` (`tests/fixtures/s1_wired.json`, reporting `no_hole` and `flow_matches` apart) and S2 is
recorded by `tests/tools/s2_job_proofs.py` (`tests/fixtures/s2_job_proofs.json`, intersecting the jobs job cases prove with
each estate's JCL census). S2 is per job (#10496): a case proves a job when every step of that job, and every step
before it, ran equal (a step IBM itself bypasses counts as IBM's outcome); a later job's refusal in the same case does
not take it away, and a job with an unequal step in any case is not proven. S3 is recorded by
`tests/tools/s3_job_proofs.py` (`tests/fixtures/s3_job_proofs.json`): an S2 job whose every step ran equal inside its
generated Spring Batch job. Where IBM itself ends a job (CardDemo `CREASTMT`, ICE043A at STEP010), the steps its
`COND=(0,NE)` bypasses are credited when the generated job bypassed them too. An alternate-index path is no data set, so it is compared by what it reads in the catalog the
generated job left. A step the harness stubbed earns nothing, and one that ran on an assumption proves nothing (see "assumed" below); the harness
reading the JCL to wire a job case is not S3. S4 and S5 are recorded by `tests/tools/s4_cycle_proofs.py`
(`tests/fixtures/s4_cycle_proofs.json`): an S3 job that also ran equal through its generated job in a declared cycle (a job
case with `"cycle": true`), where data passed between it and an online task, every step of the cycle was equal, every task's
screen showed what the case says, and nothing it read rests on an assumed outcome. The order of jobs and tasks is the case's
statement, not read from a schedule. A written job case alone counts nothing, and a level with no record reads
"not measured", never 0 (the progress page and slide, `progress_report.system_ladder`).

**Decided (owner 2026-12-07, #10208):** the S levels are **cumulative** like L0-L5: a job is at S2 only if it is also
wired (S1), S3 only if at S2. A passing job case on a job that is not wired is listed by name on the progress page and
counts below S2 until it is. **S1 and up count the operating jobs only**: `tests/tools/job_class.py`
(`tests/fixtures/job_class.json`) sorts every job into operating, build (compile, link, bind, CSD, allocation, Db2 DDL,
security) or unclassified (a step its rule cannot read), with a named reason per step. S0 counts every job; the build
and unclassified counts sit beside the S bar, never in it, and unclassified is never folded into either side.

**Decided (owner, 2026-12-08, #10496):** count S2 chain proof per JCL job, even if a later job in the same run fails.

An operating job no job case can prove is listed by name in the record's `unprovable_jobs` and stays counted in the bar
(#10497): a step runs a program the L ladder excludes, an IBM program whose output layout IBM does not publish
(DFSURGU0, CardDemo `DBPAUTP0`), or a step no oracle can run (none now). A job whose case runs only on an assumption is listed in `assumed_jobs` with the register entry it
rests on (CardDemo `TRANEXTR`, F7): not proven, and counted in the bar.

**Decided (owner, 2026-12-23):** three such jobs count as **S2 (assumed)**: CardDemo `PRTCATBL` (F4) and `TRANEXTR` (F7), and
CBSA `BTCHSQL` (Q11). The same day CardDemo `TXT2PDF1` (X88) joined them, its PDF made by our own writer, and `FTPJCLS` (X89), sending a made-up data set to a test server.
So did the jobs that build a Db2 schema with DSNTIAD (Q12), their z/OS-only statements left out and listed: GenApp `GENADB2` and
the two Example Health members of `HCZMDB2`. The count is its own ("S2 n + k assumed"), never added to the proven one.
An IBM statement or a z/OS output settles each. The list is `s2_job_proofs.ASSUMED_CREDIT`; another job needs its own
ruling.

**Decided (owner, 2026-12-23, later the same day):** such a job can go on to **S3 (assumed)** and **S4 (assumed)**, on four conditions.
The assumed counts always stand apart ("S3 n + k assumed") and are never added to the proven ones. Every assumed job names the
register entry it rests on. A job that reads what an assumed step left is assumed too, however it ran itself. And the job passes the
same test as a proven job at that level: at S3 every step of its generated job ran and compared equal. The records list them in
`assumed_jobs`; a job that has the S2 (assumed) credit and does not pass is in `assumed_not`, with the reason.

**Decided (#8888):** the default promise adds **S2** for every batch job in scope, next to the program promise above.

## 3. Per estate: "done"

An estate is done when all of the following hold:

1. Every program the customer wants migrated is at its promised level, or on an agreed refusal list (section 2).
2. **Every oracle caveat the estate relies on is listed; DIFFERS entries it reaches are accepted by the customer, ASSUMED ones disclosed.** The register ([oracle_assumptions.md](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md)) has four statuses: MATCHED, REFUSED, DIFFERS, ASSUMED. For each program the report names the ASSUMED / DIFFERS entries its commands reach. Today the report does not measure which register entries a program *actually* reaches; it lists those its commands name. The estate's list is therefore an upper bound, and the charter says so.
3. **Options are recorded with provenance, and the customer confirms every assumed one in writing (#4709).** Compiler and runtime options per estate come from the estate's own build files where they exist and are marked `assumed: IBM default` where they do not (`estate_options/*.json`: each value carries `source`, `quote`, `note`). The evidence report shows each program's effective options and provenance (#4708, in review as PR #4775). What to request, and what is assumed when it is missing: [estate_intake.md](estate_intake.md); `tests/tools/estate_intake.py <estate>` writes the customer's confirmation list.
4. **Evidence is recent at release, and the note names the commit it describes.** The release job runs `tests/tools/release_evidence_gate.py` (publish.yml): a tag fails unless the newest evidence refresh in its history merged at most 7 days before it and the commit that refresh measured is in the tag's history. The release note quotes levels as of that commit and names it. The Evidence Refresh workflow regenerates and publishes the report. (Until 2026-12-06 the gate was `evidence_report.py --check --live` at the tagged commit; no commit could pass it while translator PRs landed during the 2-3 h refresh.)
5. **Declared differences are listed and approved.** The machinery is #4051 (none exist yet). The owner approves the difference class; each one is listed in the customer's evidence report.

## 4. Policies that define correctness

- **IBM is the reference; GnuCOBOL is the instrument** (#4702). A proof says: on these scenarios the Java port equals the COBOL run by the pinned oracle (GnuCOBOL 3.1.2 `-std=ibm`, plus our CICS, Db2, LE and DISPLAY models). It is never a statement about z/OS. Where the oracle is known to differ from IBM, the register says so; where IBM is silent, the harness refuses by name rather than guess.
- **Options are a first-class input** (#4704). The same source under different options (`TRUNC`, `NUMPROC`, `ARITH`, ...) can behave differently; an estate's results are for its recorded options only, and a proof is invalidated when they change.
- **Fail loudly.** A construct that is not modelled stops the translator or the run by name. A utility step that is not run fails the job (or is logged as skipped on an explicit setting), never a silent success.
- **z/OS calibration is planned** (#4702 part 2, #6492). Until it lands, every ASSUMED and DIFFERS entry is unconfirmed on z/OS and no result is calibrated. When it lands: entries that match are promoted, entries that differ become MATCHED by a model or stay declared, and each affected level is re-measured (the pinned oracle's fingerprint changes, so evidence goes stale and is re-proved).
- **IBM-manual-backed (`ASSUMED`, oracle-unbacked) capabilities (owner ruling, 2026-12-14).** Where GnuCOBOL lacks a construct (such as `JSON GENERATE`/`PARSE`, `XML GENERATE`/`PARSE`, `EXEC CICS SOAPFAULT CREATE`, or software-signalled `CEEHDLR`/`CEE3SRP`), the translator and `cobolrt` runtime may still implement it directly from IBM's documented reference so real estates translate whole (L1) and run, provided: (1) every undocumented edge case is refused by name, (2) the behaviour is recorded in `docs/language_status/register/` and `cobolrt_rules.json` as `status: "ASSUMED"` (`calibration: "uncalibrated"`), (3) a calibration probe is tracked on #6492 so z/OS corrects any divergence later, and (4) no L2+ or S2 proof claim rests on an assumption-only oracle without an explicit per-program ruling (such as #5867).

## 5. What "supported" means for a feature (for the readiness scanner, #4723 / #4724)

A COBOL / CICS / SQL feature is **supported** only if all four hold, and the scanner prints which are missing (`tests/tools/support_matrix.py`, per burned estate, #4724):

1. **Modelled:** the translator and runtime implement it (not a hole, not refused).
2. **In the rule catalogue:** it has an entry with an ID, IBM reference, option dependencies and register status (#4711, **planned**; until it exists this condition cannot be checked and the scanner says "not yet catalogued").
3. **Proven on at least one case:** a case that runs it reaches at least L2.
4. **Calibration status:** MATCHED / ASSUMED / DIFFERS per the register, plus "calibrated on z/OS: no" until #4702 part 2.

A feature that is modelled and proven but ASSUMED is "supported, uncalibrated", not "supported".

## Decisions (owner, 2026-10-09)

1. **Default promised level.** L3 for online programs, L4 for critical programs. L2 ships only with explicit customer agreement.
2. **Assumed options.** An estate is not "done" with options marked `assumed: IBM default`: the customer confirms each assumed option in writing (intake checklist: #4709).
3. **Declared differences.** Owner approval of the difference class is enough; each one is listed in that customer's evidence report.
4. **Register entries.** DIFFERS entries an estate reaches need explicit customer acceptance; ASSUMED entries are disclosed. Until "reached" is measured, the upper-bound list (entries the commands name) is acceptable.
5. **Refusals.** Programs on a standing refusal family (for example IDMS, DL/I outside the slice above, national text) are excluded from an estate's scope by default and listed; any other refusal needs the customer's agreement.
6. **Stale levels.** An estate counts as done only at current levels (no `*`), matching the release gate.
7. **Burned vs blind.** The report labels burned estates (developed against) and blind estates; a blind-estate result is the stronger claim.
8. **Scope.** Data, JCL streams, interfaces, performance, security and cutover (#4514) stay outside this charter.
9. **Coverage bars.** L3 = 100% of paragraphs, L4 = 100% of branches, both net of reviewed infeasible outcomes (decided on #4601).
