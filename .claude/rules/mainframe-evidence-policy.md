---
description: "Owner decisions on mainframe evidence: how to report proof, which estates may be read, callee holes, level estates, system copybooks"
# Always loaded (no `paths`): owner rulings apply to any report, issue or PR, not only to the porting code.
---
# Mainframe Evidence Policy (owner decisions)

These are settled. Follow them; do not re-ask.

### 1. Evidence levels, never "proven / not proven" (owner, 2026-10-07)
Report the ladder with counts: translated (whole / holes / refused, with reasons), executed-equivalent (cases,
scenarios, diffs), paragraph % and branch %, the assumptions relied on, and the residual risk. The oracle is
GnuCOBOL plus our stub, not z/OS.

### 2. Burned estates only for case and proof work (owner, 2026-10-09)
The burned (development) estates are `estate4_draw.BURNED_NAMES` in `tests/tools/estate4_draw.py`: CardDemo, CBSA,
GenApp, zECS, DBB MortgageApplication, cicsdev async credit-card.
* **Open World level apps, L1-L4 only (owner, 2026-12-18, #11407).** Four estate-crucible level apps are development
  (burned) estates for the L1-L4 ladder: BDLD (Batch Badlands), AIXA (Alternate Index Archipelago), HKEP (The
  Hierarchy Keep) and MQSA (Warlords of the Message Seas). Cases and proofs may be written for their programs, and the
  evidence report publishes them as the burned estate `estate-crucible` (`cics_census.ESTATE_CRUCIBLE_APPS`). Det
  mutation and L5 are out of scope for them: the report caps them at L4 and never asks for mutation. Every other
  estate-crucible app keeps its rule 5 status.
* Never burn, pin or write cases for a non-burned census repo: those keep their first-contact numbers.
* A program that is whole only in a non-burned repo is out of scope: list it, don't ask.
* Before planning a "state it per case" box, grep the burned corpora (`.mainframe_corpora`) for the construct: if no
  burned program reads it, there is nothing to prove (#5221).
* Translation rankings (`cics_census.py blockers`, the blocker-slice skill's "non-burned first") still count
  non-burned programs automatically. Ranking by them is fine; reading, porting or writing cases for them is not.

### 3. The blind estate
Census and blind-estate candidate repos are counted by tools only: never open or read their code. Never suggest a
candidate without checking the ineligible list (`INELIGIBLE_LIST` in `tests/tools/estate4_draw.py`; the draw rules
and result are `docs/language_status/estate4_candidates.md` / `.json`).
* **No edited copies either (owner, 2026-11-06, #7709).** Never make an edited, patched or excerpted copy of census
  or candidate source, even one that is never printed: no "move this line and re-parse" probes. Allowed: the tools
  run over the clone as it is, with aggregate or scrubbed output. A finding that needs more is reported as "needs a
  fixture" and proven on a fixture or a burned program with the same shape.
* **Accounted means a source or clone fault (owner, 2026-11-06, #7709).** A program that needs an IBM product
  copybook or runtime GitGalaxy does not model (rule 6) is unaccounted, not a clone defect: map it as frontier work.

### 4. Callee holes (owner, 2026-10-11, #4803)
A program is not proven while any program it CALLs or LINKs to (transitively) has holes, even unreached ones.
Record its cases at the lower level, with the reason.

### 5. Level estates first (owner, 2026-10-11)
For a new estate region (utilities / JCL #4890-#4891, MQ #4892, IMS #4893, VSAM #4894) build the level
estate-crucible before support lands. Its first run is the first-time number, measured once; afterwards it is
development data.
* Once its first run is recorded (`tests/estate_crucible/levels.json` `first_run`), a level app may be promoted to a
  development estate by owner ruling; BDLD, AIXA, HKEP and MQSA were, for L1-L4 only (rule 2, 2026-12-18, #11407).

### 6. System copybooks (owner, 2026-10-11)
Never ship IBM's copybooks. A stand-in written from public docs, recorded as a register assumption, is allowed only
where GitGalaxy models the runtime behind it (LE `CEEIGZCT`: yes, #4884). MQ copybooks stay refused until an MQ
model exists (#4514). The same holds for other vendors' copybooks.

### 7. Undefined by IBM (owner, 2026-10-29, #6072)
An outcome reachable only through an out-of-range subscript or reference modification, where IBM (no SSRANGE) leaves the
result undefined and GnuCOBOL refuses (register X8, `bounds_refused`), is its own class: **undefined by IBM**, family `U`
in `tests/equivalence/infeasible_outcomes/<case>.json`.
* **Extended (owner, 2026-10-31, #6839 row J):** the same class holds for an outcome reachable only through non-digit data
  in a numeric USAGE DISPLAY item (IBM documents no result; GnuCOBOL reads `ttl=abc` as zeros, so NUMERIC passes where
  z/OS would fail it). Register C11 records the wider ruling.
* **Extended to mutants (owner ruling 2026-11-03, #7495, #7607):** a det-port mutant killed only by non-digit data in a
  numeric USAGE DISPLAY item is `undefined-by-ibm` in `det_mutation_survivors/`: accounted, never killed and never
  `equivalent`, each entry citing the item and the input (`undefined.item`, `undefined.input`). The ledger line names each
  with counts. The input stays out of the case; the mutant's old `equivalent` verdict stays removed (the oracle refuted it).
  **Over-long input (owner, 2026-12-15, #9630):** a mutant only an over-long input can catch (out-of-range field reads) is
  the same class. The entry cites the item and the input, with the oracle's kill on record. First member: cics-crucible
  HCEOC `e6421ebb5a`.
  First members: CBSA UPDCUST `ab6f13f763`, `0e4d7d1e73`; UPDACC `eb7aa72523`, `bee9666e07`.
  **Empty PARM, CBACT04C only (owner, 2026-12-17, o545, #11193):** CardDemo CBACT04C's empty-PARM case is behaviour IBM
  leaves undefined, so `carddemo-intcalc` `8b0eeee56a` is `undefined-by-ibm`. No kill can be recorded (the unmutated port
  differs from the COBOL run there too): the evidence is that `port-differs` attack, and the mutant is named in
  `det_mutation.RULED_UNDEFINED`. Another program or mutant needs its own ruling.
  **KEY-LN 26, CBSTM03B only (owner, 2026-12-21, o571, #11193):** CardDemo CBSTM03B with a LK-M03B-KEY-LN of 26 is a
  reference modification past the 25-byte LK-M03B-KEY, which IBM leaves undefined and GnuCOBOL refuses, so
  `carddemo-cbstm03b` `b0a0dbd3bf` is `undefined-by-ibm`. No kill can be recorded: the evidence is that `refused` attack,
  and the mutant is named in `det_mutation.RULED_UNDEFINED`. This mutant only (`9f2227302c` and the rest unchanged).
  **Non-numeric ACCT-ID, CBSTM03A only (owner, 2026-12-22, #11193):** CardDemo CBSTM03A `f6287a0ed1` (the STRING delimiter
  of ST-ACCT-ID) is separated only by an ACCT-ID holding 'X' or '*', non-digit data in a numeric DISPLAY key, so it is
  `undefined-by-ibm`. No kill can be recorded (the unmutated port cannot load such a record): the evidence is that
  `port-differs` attack, and the mutant is named in `det_mutation.RULED_UNDEFINED`. This mutant only.
  **Initial content of a no-VALUE item, COPAUA0C only (owner, 2026-12-29, #11193):** CardDemo COPAUA0C `3152768062` (the
  first content of PA-RQ-MERCHANT-CATAGORY-CODE) is separated only by a first request that ends before the field. IBM leaves
  the first content of WORKING-STORAGE with no VALUE clause undefined (register L3), so it is `undefined-by-ibm`. The kill on
  record rests on GnuCOBOL's spaces, so the input stays out of the case. This mutant only: another needs its own ruling.
  **COMMAREA past EIBCALEN, COACTUPC only (owner, 2026-12-31, #11193):** CardDemo COACTUPC `e56d69dc07` (the reset of the
  DFHCOMMAREA storage at task start) shows only in bytes past EIBCALEN, and IBM is silent on what a program reads there
  (register X23), so it is `undefined-by-ibm`. No kill can be recorded: the oracle and the port both stop at that
  reference. The evidence is that `survived` attack, and the mutant is named in `det_mutation.RULED_UNDEFINED`. This
  mutant only.
* **CBSTM03B null DTO (owner, 2026-12-22, #11193):** `carddemo-cbstm03b` `073664bc44` deletes the early return the Java
  port takes when its DTO argument is null. A COBOL CALL cannot pass a null DTO, so it is `unreachable`.
* Report it by name with counts (the evidence report's "undefined by IBM" line). Never as proven, never as infeasible: an
  input does reach it, and IBM does not say what happens.
* The branch bar is taken net of it, as of stated infeasible outcomes; a proof that reaches one still refutes the entry.
* First members: BNK1CAC `ED010` 611:true, 637:true, 637:false, 717:true; ZECS001 `1310-TTL` 704:false (non-digit). The harness slice that would judge them is queued
  in #6072 (Remaining slices).

### 9. Practically unreachable (owner, 2026-11-04)
An outcome an input does reach, but only through a run of seeded `FUNCTION RANDOM` draws whose probability no test can
draw, may be netted from the branch bar by an **owner ruling per case**: family `P` in
`tests/equivalence/infeasible_outcomes/<case>.json`, listed in `PRACTICAL_CASES` (`tests/tools/infeasible_outcomes.py`),
which refuses the family anywhere else. It overrides, for those cases only, the 2026-11-03 #7577 ruling that such an
outcome stays unnetted.
* Report it by name with counts (the evidence report's "practically unreachable" line). Never as proven, never as
  infeasible: #7577's solver finds the input.
* A proof that reaches one still refutes the entry.
* First member: CBSA BANKDATA `GOD010` 917:true (`IF OPENED-DATE-ATTEMPTS > 100`, 100 failed opened-date draws in a
  row, probability under 15^-100). With it BANKDATA's branch bar is 47/47 net (100%) and the program reads L4.

### 8. Refused by design (owner, 2026-11-03, #5106)
A program whose remaining holes are constructs no oracle can back (GnuCOBOL has no Language Environment runtime and no
CICS web services), or breadth work no ladder program needs, is **refused by design**: it stays at L0 as a stated
boundary, is left off the ladder, and is reported in its own row (`refused_by_design` in
`tests/tools/ladder_exclusions.py`, with its issue and reason). Never build a model on assumptions alone to lift one
program: it would be the weakest claim in the evidence. Asked for as a demo, such work is labelled assumed
(IBM-documented), never proven.
* First member: DBB `epscsmrd.cbl` (LE `CEEHDLR` / `CEEHDLU` / `CEE3SRP`, `SOAPFAULT CREATE`, `SET TO ENTRY`, `PIC N`).
* **Lifted for epscsmrd (owner, 2026-12-15, #11114):** DBB `epscsmrd.cbl` is no longer refused by design. Its LE condition
  handling, `SOAPFAULT CREATE` and XML conversion are modelled as ASSUMED (registers L8, X82-X84) and every program in
  it translates with no hole (L1). It is off the exclusion list and reported at its own level. No oracle backs those
  constructs (GnuCOBOL has no LE runtime, CICS web services or XML PARSE), so it earns no L2+ from an assumed model: an
  equivalence case cannot compare it, and its level stays L1 until z/OS calibration (#6492). Every other program that
  fits the original rule stays refused by design.

### 10. A source defect needs a citation and a review (owner, 2026-11-06, #7709, #7964)
A gap may be named a **source defect** (a `source defect` row in `gap_prevalence.OWNERS`, which makes it accounted) only
when its owner text carries an IBM citation (manual and page, or the documented compiler message) and an Opus review has
read that citation against the gap's shape.
* The label flip-flopped three times without one (#7853 -> #7859 -> #7860): no citation, no label; the row stays an open gap.
* The citation is IBM's, not a GnuCOBOL message: IBM is the reference (rule 1).
* A clone fault (the estate COPYs a member it never published) is not an IBM rule: cite the clone's own evidence
  (counts from the tools, never an excerpt, rule 3) and the Opus review still applies.
* A product dependency (rule 6) is never a source defect: it stays unaccounted frontier work.
* The `estate-trial` skill carries the checklist.

### 11. One borrowed GenApp copybook (owner, 2026-12-12, #9631)
`health-hcprestw` takes `LGCMAREA` from `cics-genapp/base/src` through the LAST entry of its `copy_dirs`, so that HCPRESTW's
PUT path can LINK HCP1BU01, whose source COPYs a member the health estate does not publish (register X81). It narrows the
2026-11-08 ruling for this use only.
* This member, this case and HCP1BU01's own translation survey (below). No other case, program, estate or member is
  borrowed without a new owner ruling (`test_borrowed_copybook_9631.py` holds both lists).
* Never copy GenApp text into the repo or into the health clone.
* **Owner, 2026-12-16 (#11170):** HCP1BU01 is on the ladder with this member borrowed, superseding "out of the ladder".
  The translation survey takes it for that program only (`det_survey.BORROWED_COPY_DIRS`, register X85). The program
  still does not build as published.
* **HCPRESTW stays below L4** under the callee-holes rule (section 4; owner, 2026-12-12): HCP1BU01 LINKs `LGUCDB01` and
  `LGSTSQ`, which the estate does not hold. No waiver, although neither LINK is reached and its own net branches are all
  taken.
* **Owner, 2026-12-16 (#11192):** a callee the estate does not hold and a corpus we already hold does is borrowed, and
  each borrowed member is recorded (source repo, commit, path, licence, case) in `estate_health_apis.md` and the register.
  Borrowed members do not become ladder programs. Ask before cloning a new repo to find a callee. HCPRESTW's chain is not
  borrowed yet: two of GenApp's programs have holes until the forge sees them (`estate_health_apis.md`, "Not here").

### 12. L5 and gap entries nothing still measures (owner, 2026-12-21, #11662)
A `harness-gap` / `case-gap` entry in `det_mutation_survivors/<case>.json` is **open work by its own text**, never
accounted (`det_mutation.ACCOUNTED` is `equivalent`, `unreachable`, `undefined-by-ibm`; `det_mutation.GAPS` is the other
two). A live survivor holding one is unaccounted and keeps its program at L4 -- that part always worked.
* **The hole (measured 2026-12-21):** a ledger is a superset of its entry's survivors and nothing drops an entry when
  its mutant leaves the sample, while `account` walks only the entry's `survived`. So a gap entry whose mutant the run
  no longer carries was read by nothing, and five cases sat at L5 holding 78 such entries -- the port moved, the
  mutation site changed id, and a named weakness went quiet instead of being closed.
* **Ruling: no L6 rung** (that L6; section 14 has a different one)**.** An L6 of "L5 plus every gap closed" was proposed and **declined**: 147 of 164 cases would
  have had it free on day one, it restates what L5 already claims rather than raising the bar, and a third of the
  entries it would flag are closed gaps nobody deleted. A rung needs a distinct, independently-earned condition --
  the same test the issue itself applied against L7-L10.
* **Instead, L5 notices.** A gap entry is **orphaned** when the current entry neither carries its mutant as a survivor
  nor killed it (`det_mutation.orphaned`). Any orphaned entry keeps the program at **L4** until it is deleted (the gap
  really is closed) or re-triaged against today's port. This is the staleness family of #5862, not a new level.
* A gap entry whose mutant the entry **killed** is not orphaned: the kill is the evidence the gap closed. It is stale
  bookkeeping to delete (`det_mutation.refuted`'s note already says so) and does not hold the program down.
* `tests/tools/l5_gap_report.py` lists both kinds per case (`--l5-only`, `--ids CASE`).

### 13. L5 floats (owner, 2026-12-22)
The L5 definition is unchanged: every surviving mutant accounted `equivalent`, `unreachable` or `undefined-by-ibm`.
What changed is that nothing records it. Like L0-L4 and S0-S4 it is read at report time from the latest run.
* The runs (`det_mutation/`) and the verdicts the nightly settles from the port's text (`det_mutation_auto/`) are not
  on main: Evidence Refresh publishes them to the `generated` branch (`det_mutation.py fetch` reads them back). A
  missing or unreadable run reads as L4.
* **L5 slides like L0-L4 (owner, 2026-12-28).** A stale run (the case, corpus, survivors list or det port moved since
  it ran) keeps the level it measured, shown stale (`L5*`), exactly as a stale coverage measurement keeps L2-L4
  (#4730), until the nightly re-measures it. Only a run that finds an unaccounted survivor (or a sibling kill that no
  longer dies, `lost_kills`) takes a program below L5. Why: 2026-12-28 the `--groups` default (#12291) moved 371
  ports; the nightly could not re-run them all in one night and every one it had not reached dropped to L4 at once,
  though nothing had been found wrong with it.
* **What a run finds is never a red night.** A stated claim the run kills, or a lost sibling kill, is a report
  warning and a work item; a step that runs out of time leaves its cases for the next night. The nightly fails only on
  an error (a result that errored, a survivor not re-run, the runs not fetchable).
* **No PR earns or keeps L5.** Never restate survivors or re-run a ledger because a PR moved a port or a case, and add
  no test or CI job that asserts a case is at L5 (or a count of L5 cases). Tests of the tool use fixtures.
* The notes (`det_mutation_survivors/`) stay on main and are optional: write one to raise a case. CI checks only that
  a new note is honest (an attack on record, no one template on many mutants).
* A stated mutant that a run kills is a report warning: remove the note.
* A translator change that indents a line, or adds one like it, re-keys its mutant. The nightly carries an
  `equivalent` / `unreachable` verdict to the new id only when the file, method, operator and line before / after are
  the same and it is the only such site in both ports (`det_mutation.carried`). Anything else stays unstated.

### 14. L5 is a sample, L6 is every mutant (owner, 2026-12-31; tried on COACTUPC)
"Mutants accounted for" read as all of them. On 2026-12-31, 34 of CardDemo's 42 L5 programs were sampled; COACTUPC had 135 of
14,088 mutants run, in 47 of its 452 units of code (a method, or a class's fields).
* **L6:** every mutant in scope was run, and every survivor is accounted for.
* **L5:** the same for a random sample that follows the code: of every unit, 10% of its mutants, at least 5, all of them in a
  unit with 5 or fewer (`det_mutation.py run CASE --density 0.1`). A flat number was rejected: it bounds the share of
  holes, not how many a large program holds, and it can leave a method out.
* **What L5 says.** A hole is a survivor that is not accounted for. With none found, and every reason right, there is under a 5%
  chance that 29 or more are left in the port, whatever its size. It never says there are none.
* **The sample must be fresh.** A sample that found a hole is spent once the case is fixed against it: earn L5 on a new `--seed`.
* **The reasons are checked too.** A second reader who has not seen the first one's reasoning checks the survivors a person or
  model explained; a wrong reason hides a hole (3 of 24 were wrong in the 2026-11-01 audit).
* **Always name the sample:** `L5, 2,304 of 14,088`, never "all mutants". An L5 from the old sampler (about 150 mutants, taken in
  turn from each kind of mutation) is reported as "L5 (old rule)"; it is not dropped to L4.
* **In the reports** (`det_mutation.summary`): `l6` is every mutant run, `old_rule` an L5 from the older sampler. Programs on the
  old rule are the L4-L5 queue (#11193); each leaves it with a run at `--density 0.1`. All 34 of CardDemo's sampled programs
  are short of the rule, including the 14 that ran 10% or more: every one has a method with too few.
* **The trial (COACTUPC, 2026-12-31, seed 1)** kept the density. 2,304 of 14,088 run: 1,054 killed, 1,228 survived, 22 did not
  compile. At least 129 survivors are real holes that the old sample of 135 had not shown, so COACTUPC is not at L5. Three
  `timeout` verdicts counted as kills were the runner stalling: prove a `timeout` alone before believing it.
