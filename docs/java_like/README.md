# Java people want to read: findings and plan

The det port proves that the translated Java behaves exactly like the mainframe program (313 cases). This page is about
the other half: whether a Java team would want to read and keep that Java. It records what we measured, what we
learned, and the plan. Milestone: **Java People Want to Read 📖** (#47); plan and checklist: epic #10900.

Started 2026-12-10/11. Earlier readability work (structured / typed / groups / idiomatic styles, #4715) is in the
Translator milestone and `docs/language_status/det_port_design.md`.

## The method

1. **Write the Java we want, by hand, for a real program**, and prove it on the same equivalence case as the det
   port (`tests/java_targets/<case>/`, skill `.claude/skills/java-target/`). A target that proves shows the
   behaviour can be met in clean Java; its README maps every piece to the translator stage that would produce it.
2. **Prototype a stage behind `GITGALAXY_DET_PROTO`** and spot-check it in minutes on a fixed sample
   (`tests/tools/java_spot.py`: proof plus a `VERDICT: BROKEN | BETTER | MIXED | WORSE | NO SIGNAL` line). Prove all
   313 cases only at milestones, then promote the stage into the Java-like profile (skill
   `.claude/skills/java-proto-loop/`).
3. **Measure with one tool**, `tests/tools/java_likeness_score.py`: runtime calls, dispatch markers, byte-backed
   field share and method sizes per 100 code lines, plus file-archetype nativeness against real Java projects.

## The three targets (2026-12-11)

| target | shape | proof | code lines | runtime calls / 100 lines | byte-backed fields | methods > 60 lines |
|---|---|---|---|---|---|---|
| CBSA INQCUST | CICS, VSAM, abend handler | 30/30 + 30 via the REST facade | 674 vs 980 | 19.7 vs 55.2 | 36% vs 64% | 0 vs 9% |
| CardDemo READACCT (CBACT01C) | batch, 3 output files, COMP-3, assembler date routine | 16/16 (main + 15 fault runs) | 353 vs 747 | 13.6 vs 44.0 | 0% vs 61% | 0 vs 0 |
| GenApp update-customer chain | CICS, Db2, LINK chain of 4 programs | 56/56 (4 cases, each also via the facade) | 747 vs 2,387 | 15.3 vs 30.4 | 0% vs 44% | 0 vs 11% |

Target vs det port (P2 Java-like profile: `--style structured --typed --groups --idiomatic`), measured with
`java_likeness_score.code_markers` after its fix in #10899. "Runtime calls" in a target are all at the boundary
(record codecs, CICS adapter, SYSOUT); the rules classes have none.

Each target has three layers: domain records and rules with no cobolrt (`customer/`, `account/`), a thin adapter
for CICS / Db2 / files, and record codecs at the boundary. Each keeps the det port's public entry, so the same
harness drives both.

## What we learned

**How far.** The project shell is close: the forge already scaffolds a Spring project. The method-level Java is
weeks of mechanical, proven stages, not months. Domain design (names, where class boundaries go) is the far part.

**Control flow is not the main gap.** READACCT has no GO TO. On GenApp the `jumps` prototype removed the
dispatcher without changing size or runtime-call density. The bulk of the gap is data representation (typed records
instead of byte storage) and recurring house idioms.

**The biggest single piece is separating rules from I/O.** In all three targets the rules read and write domain
fields only, and every EXEC CICS / EXEC SQL / file verb sits behind a small interface whose adapter keeps the exact
command. Nothing in the translator does this yet (#10906).

**Stages compound.** A stage is a translator rule, so it lands on every proven case at once and is re-proved:
- `jumps` was designed backwards from INQCUST and cut dispatcher programs from 62 to 30 of 244;
- #10845, aimed at unused byte-backed fields, removed about 9,800 of 22,800 field declarations estate-wide;
- house idioms repeat: CardDemo's file-status idiom is in 8 of its 12 batch programs, `9910-DISPLAY-IO-STATUS` in 6,
  GenApp's `WRITE-ERROR-MESSAGE` in 3.

Stages also unlock each other: structured control flow lets data become locals; typed fields let `Cobol.move` become
`=`; the boundary decode (#10822) makes REDEFINES variants cheap. A stage can look flat alone and pay off with the
next one. Returns taper in the tail (the last dispatcher programs each have their own reason). Domain naming barely
compounds unless the targets show recurring moves.

**Fidelity stays; rulings decide deviations.**
- Boundary decode: a record written from outside is decoded into typed fields; invalid numeric bytes raise a data
  exception on use (owner, 2026-12-11, #10822). P0 stays IBM-exact.
- GenApp dates every incident 01/01/1900 (ABSTIME kept in `S9(8) COMP`): kept as is (owner, 2026-12-11).
- READACCT's `OUT-ACCT-CURR-CYC-DEBIT` is set only when the debit is zero, so account 51 inherits 2525.00: a source
  defect, kept and made explicit in the target.
- A LINK cannot become a plain Java call under the equivalence contract (the cases compare LINK events): it is a port
  call whose adapter still LINKs.

**Measurement fixes.** `java_likeness_score.py` missed most runtime calls (unqualified nested cobolrt classes such as
`StringPart`, `Clause`; `Funcs`, `Sysout`, `DetSql`, `CobolRecords`) and counted Java constants as COBOL-style names;
fixed in #10899. The det port's own `compute_readability` keeps its narrower regex so spot snapshots stay comparable.

## Prototype stages so far

| stage | switch | result |
|---|---|---|
| REDEFINES record variants | `variants` | MIXED: 13/13 proved; typed share 0.277 → 0.585, but lines +20% and runtime calls +15% (plumbing). Pivot: #10905 |
| GO TO exits, HANDLE ABEND / CONDITION exits | `jumps` | BETTER: dispatcher programs 62 → 30 of 244; full 313/313 proved |
| forward skips (labelled block break) | `jumps` | 13/13 proved; CardDemo THRU-EXIT skips lowered |
| ending jumps (GO TO into a path that ends the task) | `jumps` | 30/30 of the still-dispatching cases proved; 27 → 26 |

What still holds the dispatcher (30 programs): HANDLE AID / PUSH-POP HANDLE (#10903); GO TO out of a nested
PERFORM (COACTUPC, COCRDUPC, XFRFUN; #10902); ALTER, GO TO DEPENDING, recursive PERFORM (#10904).

## The plan

Epic #10900 holds the checklist; in short:

1. **Data and control flow** (in flight): #10822 boundary decode, #10901 promote `jumps`, #10905 variants as Java
   records, #10912 rewrite safe cobolrt call sites as plain Java (91.7% of 31,773 sites are safe, #10840).
2. **Shape** (new mechanical stages): #10906 rules separated from I/O, #10907 domain records and status enums,
   #10908 populate-then-WRITE as constructors and OCCURS as lists, #10909 the idiom library, #10910 one COMMAREA
   binding helper, #10911 inline single-use paragraphs, #10913 det services as Spring components.
3. **Control-flow tail**: #10902, #10903, #10904.
4. **Throughout**: #10914 more targets (a BMS screen program, DL/I or MQ, a batch job with SORT / IDCAMS), #10916
   classifier, #10917 a translate-only likeness ratchet (later).
5. **Research**: #10915 model-assisted naming and class boundaries, kept only where the proof passes.

## Where things live

- Targets: `tests/java_targets/<case>/` (README: layout, comparison, prove steps, stage mapping).
- Prototype switches: `det/program.py` `proto()`; unit tests `tests/cobol_mainframe/test_det_proto_jumps.py`.
- Spot loop: `tests/tools/java_spot.py`, cases `tests/tools/java_spot_cases.txt`.
- Score: `tests/tools/java_likeness_score.py`.
- Skills: `.claude/skills/java-target/`, `.claude/skills/java-proto-loop/`; workflow `.claude/workflows/java-targets.js`.
