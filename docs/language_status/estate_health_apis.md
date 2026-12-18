---
description: "*2026-11-09. IBM example-health-apis, the first blind estate (trial-001), promoted to a pinned development (burned) estate after trial start."
---
# Development estate: IBM example-health-apis

*2026-11-09. The repository `ibm/example-health-apis` (Apache-2.0) was the first blind estate: trial-001 of #8073 started
on it (#8119, PR #8154), so its first-contact numbers are measured and recorded. Under Amendment 3 of the pre-registration
(#8141) it is now promoted to a pinned corpus and BURNED: it is read, keyed and may carry cases from here on. The
first-contact numbers stay as measured; nothing here edits them.*

## What it is

Pinned corpus `example-health-apis` (`tests/cobol_mainframe/corpora.json`) at
`9cfe321e2028f4f91a780bbb7d4cbb8393565f76`. 29 COBOL CICS programs under `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/` (the
health-care patient, medication, visit and threshold APIs, DB2 access programs and the BMS menu front end), with their
copybooks and the BMS maps (HCMAPS). The excerpt (`refraction_excerpts/example-health-apis/`) carries 7 files.

## Burned, and the census

`estate4_draw.BURNED_NAMES` holds the repository name, so `cics_census.py` counts its programs as burned. The frozen draw
is untouched (`estate4_candidates.json` is not edited). Program totals before and after are in the PR body, counts only.

## Ground truth

The answer key (`tests/cobol_mainframe/answer_key/example-health-apis.json`) covers the 29 programs: units, extents,
program ids and calls, checked against source and then by a two-batch blind census (Task A agreed on all 186 units; the
only disagreements were the SQLCA convention, each ruled with a written reason). Every other section (SQL access, data
moves, commarea, CICS resources, BMS, JCL) is drafted and left unsigned.

The repository ships `COPYLIB/SQLCA.cpy`; the engine reads the shipped copy while the key treats SQLCA as
system-supplied. Both readings are recorded (ledger cause `system_copybook_resolved_to_shipped_copy`).

## Ledger

61 ground-truth mismatches are triaged in `ground_truth_ledger.json`. One engine defect surfaced: a MOVE whose source is
followed by a comma is missed (D057 in `field_testing.json`, draft tier, not fixed here).

## Equivalence cases (#8121)

*2026-11-11.* The L2 goal is the 28 eligible programs (owner ruling 2026-11-08: HCP1BU01 COPYs `LGCMAREA`, which the
clone does not ship, so it is out of scope by the missing-source rule; the owner reversed that on 2026-12-15 for HCP1BU01
only, as HCPRESTW's LINK target, and on 2026-12-16 put it on the ladder, see "Not here"). Each program has a case under
`tests/equivalence/health-<program>/`, landed one family per PR. Levels are read from the evidence report on the
`generated` branch, never from this page. Read it with:
`python tests/tools/generated_branch.py show docs/language_status/evidence_report/example-health-apis/report.md`.

| family | programs (cases) | PRs |
|---|---|---|
| Menu and errors | HCAZMENU, HCAZERRS | #8191 |
| Visit | HCAVDB01, HCV1BA01 | #8217 |
| Threshold add | HCATDB01, HCT1BA01 | #8220 |
| Patient add | HCAPDB01, HCAPDB02, HCP1BA01 | #8222 |
| Medication add | HCMADB01, HCMADB02, HCMABA01 | #8224 |
| Inquire (patient, visit) | HCIVDB01, HCIPDB01, HCV1BI01, HCP1BI01 | #8227 |
| Medication inquire | HCIMDB01, HCM1BI01 | #8233 |
| Threshold inquire | HCITDB01, HCT1BI01 | #8254, #8270 |
| Screen front ends | HCMAPL01, HCM1PL01, HCP1PL01, HCT1PL01, HCV1PL01 | #8229, #8235, #8238, #8231, #8247 |
| REST wrappers (validation and abend paths) | HCPRESTW, HCTRESTW, HCMRESTW | #8264 |

*L3 to L4 on the Db2 family (2026-11-11).* The Db2 programs stopped at L3 on one mechanism: an `EVALUATE SQLCODE` whose
`WHEN -913` and `WHEN OTHER` arms are reached only by a stated SQL fault (the enumerated default for a SELECT INTO is
100). Scenarios with `sql_faults` now take those arms in HCIPDB01, HCITDB01, HCIVDB01 (both SELECTs) and HCIMDB01 (the
loop FETCH), and HCMADB02's open arms were its frequency values, not SQL. Net branches in the det sweep: HCIPDB01 8/8,
HCITDB01 8/8, HCIVDB01 14/14, HCMADB02 11/11, HCIMDB01 12/14. HCIMDB01's two open arms are the loop FETCH's `WHEN 0`
(needs a second row, which overruns the one-entry `CA-MEDICATIONS` table: register X8; stated undefined by IBM, family U,
evidence policy section 7, #9996) and
`IF ws-counter > 0` false at line 226 (stated as family C: the loop runs only after `LOAD-COMMAREA` made `ws-counter` at
least 1; `branch_solver.py` still reports a witness because it does not follow the loop counter, so the entry rests on
the program text).

*Screen front ends (2026-11-11).* HCMAPL01's seed now holds one patient, so `158:false` is taken (the open arm was a -305 on null
seed columns, not #8225); HCV1PL01 gains `inquire-visit-select-fails` (HCIVDB01 SELECT -904 makes HCV1BI01 return 98), 19/20 net
branches. Open: HCMAPL01 `WHEN 70` at line 179 (9/10; no callee sets 70, but `branch_solver.py` reports a witness, so no infeasible
entry) and HCV1PL01 `52:true` (needs an incoming COMMAREA: the java-facade refuses one for a program with no DFHCOMMAREA).
*Since closed:* HCMAPL01's `WHEN 70` is stated infeasible (family C, 9/9 net) and HCV1PL01 takes `52:true` with a
raw-bytes COMMAREA (#8317, 20/20 net); see "L4 count".

*Threshold add (#9631).* HCATDB01's `130:true` (`EIBCALEN` under 18, return '98') is stated infeasible (family G): every
such COMMAREA makes line 108 read `CA-PATIENT-ID` past `EIBCALEN` first, which the oracle refuses (register X23). It is
not claimed that z/OS stops there.

## L2 on the health programs (#9631)

*2026-12-15.* The owner accepted the #9631 item "L2 on the health programs" as done with three of these four programs
still below L4. The levels are those of the published evidence report (`generated` branch, `2ef3596978`), a snapshot
from recorded measurements with no new proofs. "Net branches" leaves out the reviewed infeasible outcomes.

| program | level | paragraphs | net branches | why not higher |
|---|---|---|---|---|
| HCM1PL01 | L4 | 11/11 | 8/8 | n/a |
| HCMRESTW | L3 | 10/12 | 15/15 | LINKs HCM1BA01 and HCM1BU01, which the estate does not hold |
| HCPRESTW | L4 | 12/12 | 21/21 | n/a (its callees are borrowed, #11192) |
| HCTRESTW | L3 | 12/12 | 19/21 | two outcomes are open: it LINKs HCT1BU01, whose source is in no corpus |

The reasons are set out under "Not here".

## L4 count (#9631)

*2026-12-16.* The published evidence report (`generated` branch `2ca61924f4`, translator commit `3a1822beb9`) reads, of
29 programs: **L4 25**, L3 3 (HCMRESTW, HCPRESTW, HCTRESTW), L0 1 (HCP1BU01), L5 0, none stale. Of the eight programs
#9631 named, five are at L4 and three at L3. This is a snapshot with no new proofs; re-read the current counts
(`summary.histogram`) with
`python tests/tools/generated_branch.py show docs/language_status/evidence_report/example-health-apis/report.json`.
That snapshot predates #11192, which lifts HCPRESTW to L4.

## Not here

* **HCP1BU01** (patient update): L2 before #11318 (it ran only as HCPRESTW's LINK target), now with its own case
  `health-hcp1bu01` (COMMAREA scenarios, #11318): 4 of 4 paragraphs and 5 of 8 branch outcomes taken, the other three
  stated infeasible (family G, the error path's `IF EIBCALEN > 0` that only a zero EIBCALEN reaches; the solver confirms
  all three), so the net branch bar is 5 of 5. It is on the ladder with a borrowed member (owner ruling 2026-12-16, #11170; it still does not
  build as published, because `LGCMAREA` is absent from the clone). The borrowing:

  | member | source repo | commit | path | licence | used by |
  |---|---|---|---|---|---|
  | `LGCMAREA` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/src/lgcmarea.cpy` | EPL-2.0 (checked 2026-12-15) | cases `health-hcprestw`, `health-hcp1bu01` (last `copy_dirs` entry, register X81); the translation survey of HCP1BU01 (register X85) |
  | `LGUCDB01` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/src/lgucdb01.cbl` | EPL-2.0 | cases `health-hcprestw`, `health-hcp1bu01` (register X81) |
  | `LGUCVS01` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/src/lgucvs01.cbl` | EPL-2.0 | cases `health-hcprestw`, `health-hcp1bu01` (register X81) |
  | `LGSTSQ` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/src/lgstsq.cbl` | EPL-2.0 | cases `health-hcprestw`, `health-hcp1bu01` (register X81) |
  | `LGPOLICY` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/src/lgpolicy.cpy` | EPL-2.0 | cases `health-hcprestw`, `health-hcp1bu01` (register X81) |
  | `db2cre.jcl` | github.com/cicsdev/cics-genapp | `f6f3f4b2580d31b7d8dcc31ce3e3676f4cceaaaa` | `base/cntl/db2cre.jcl` | EPL-2.0 | case `health-hcp1bu01` (`db2.ddl` and `db2.seed`, register X81) |

  They are read from the sibling checkout at run time and never copied into this repo. Nothing else is borrowed
  (`test_borrowed_copybook_9631.py`). With `LGCMAREA` the survey translates HCP1BU01 whole and the port compiles. The
  other four are its LINK chain (owner ruling 2026-12-16, #11192): HCP1BU01 LINKs `LGUCDB01` and `LGSTSQ`, `LGUCDB01`
  LINKs `LGUCVS01` and includes `LGPOLICY`. They are not ladder programs of this estate. The "L4 count" above predates
  this.
* **REST wrapper PUT paths** (HCPRESTW, HCTRESTW): GET and POST succeed against the seeded tables and both programs run
  every paragraph (three arms each are stated infeasible, family R: the `IF` after the closing `RETURN` and after
  `ASSIGN CHANNEL`). HCPRESTW's case now runs the PUT update too and takes all 21 net branch outcomes: HCP1BU01 builds
  with `LGCMAREA` borrowed from cics-genapp for that case only (owner ruling 2026-12-12, evidence policy section 11,
  register X81). That program accepts only request id `01UCUS` and HCPRESTW sends `01UPAT`, so the update returns a code
  HCPRESTW ignores and changes no row; its own LINKs (`LGUCDB01`, `LGSTSQ`) are not reached. Both are borrowed (see
  HCP1BU01 above) and the case translates them with no hole, so the callee-holes rule (evidence policy section 4) no
  longer holds HCPRESTW below L4. No scenario reaches them.
  HCTRESTW LINKs HCT1BU01, whose source is in no corpus, so nothing can be borrowed: 19 of 21 net branches, a stated
  L3 boundary (#9631). HCMRESTW now
  has every net branch outcome taken, but the net bar leaves out two paragraphs and 8 branch outcomes stated undefined by
  IBM (family U: its POST and PUT paths read the medication list at subscript 0, and its GET path needs the `HCIMDB01`
  store below) and 3 stated unreachable (family R). Those are not proven runs. It LINKs HCM1BA01 and HCM1BU01, which the
  estate does not hold, so the report holds it at L3 under the callee-holes rule (evidence policy section 4, #4803;
  `LEVEL_CAPS` in `tests/tools/evidence_report.py`).
* L3 and L4 work (paragraph and branch coverage) for these programs is a later slice of #8121. HCT1PL01 gained PF3,
  PF12, CLEAR and MAPFAIL scenarios and now runs every paragraph; its one open branch (`EIBCALEN > 0`) is a harness
  limit (a `layout_only` COMMAREA cannot state an incoming COMMAREA), not an infeasible outcome (*since closed:* #8317
  drives it, 18/18 net). HCM1PL01's medication
  list cannot be run by the oracle: `HCIMDB01` stores `CA-MEDICATIONS (n)` while the `OCCURS 0 TO 50 DEPENDING ON`
  count is still 0, which GnuCOBOL refuses (register X8). Levels are read from the generated report, not this page.
  HCM1BI01 gained one-row patients with frequency '1' to '4' and a zero-count scenario, so its `EVALUATE CA-FREQUENCY` arms run.
  *Since:* HCM1PL01 reads L4, with the four outcomes that need a listed medication stated undefined by IBM (family U),
  not proven.
* **The grouping is closed.** Every eligible program sits in one family above and every family has landed. What is
  left of #8121 is not case data: the REST success paths (code or the owner ruling), `det/hfp.py` for the DTO
  Double / Float programs (#8076), and the L3 / L4 climb. *Since:* #8121 and #8076 are closed; see "L4 count" for where the climb stands.
