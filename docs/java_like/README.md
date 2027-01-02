[GitGalaxy](../../README.md) / [docs](../README.md) / **java_like**

# Jobol to Java in 1 easy step: findings and plan

[GitGalaxy](../../README.md) / [docs](../README.md) / **java_like**

The det port proves that the translated Java behaves exactly like the mainframe program (313 cases). This page is about
the other half: whether a Java team would want to read and keep that Java. It records what we measured, what we
learned, and the plan. Milestone: **Jobol to Java in 1 Easy Step ✨** (#47); plan and checklist: epic #10900.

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
3. **Clean up a det port with a model, under the proof.** The brief for any agent is `docs/java_like/cleanup_brief.md`;
   `tests/tools/java_cleanup.py prove CASE --clean DIR --work W` lays the cleaned files over the det port, proves the
   case and prints one verdict (the first failing run and field), and logs iterations, tokens and dollars per program
   (#10922).
4. **Measure with one tool**, `tests/tools/java_likeness_score.py`: runtime calls, dispatch markers, byte-backed
   field share and method sizes per 100 code lines, plus file-archetype nativeness against real Java projects.

## The three targets (2026-12-11)

| target | shape | proof | code lines | runtime calls / 100 lines | byte-backed fields | methods > 60 lines |
|---|---|---|---|---|---|---|
| CBSA INQCUST | CICS, VSAM, abend handler | 30/30 + 30 via the REST facade | 674 vs 980 | 19.7 vs 55.2 | 36% vs 64% | 0 vs 9% |
| CardDemo READACCT (CBACT01C) | batch, 3 output files, COMP-3, assembler date routine | 16/16 (main + 15 fault runs) | 353 vs 747 | 13.6 vs 44.0 | 0% vs 61% | 0 vs 0 |
| GenApp update-customer chain | CICS, Db2, LINK chain of 4 programs | 56/56 (4 cases, each also via the facade) | 747 vs 2,387 | 15.3 vs 30.4 | 0% vs 44% | 0 vs 11% |
| CardDemo SORTTEST STEP05R (DFSORTST) | DFSORT include-and-sort utility step, no program logic | 2/2 (SORTOUT 20/20 records + `sortin-eof` fault run) | 148 vs 215 | 2.0 vs 26.1 | 0% vs 88% | 0 vs 0 |
| CardDemo job TRANTYPE (no program) | three IDCAMS steps: delete, define, load a KSDS | compared with the IDCAMS model, 12 cases; no compiler oracle | 116 vs 1,177 (the interpreter) | 0 vs 0 | 0% vs 0% | 0 vs 7% |
| CardDemo CODATE01 | MQ request and reply under CICS | 17/17 + 17 via the facade | 436 vs 1,060 | 4.6 vs 43.4 | 33% vs 23% | 0 vs 3% |
| CardDemo COACTUPC | CICS BMS screen program, 51 GO TO, field edits | 249/249 + 249 via the REST facade | 1,630 vs 6,316 | 1.9 vs 91.7 | 0% vs 62% | 1% vs 8% |

The same work on a second application, and what it says about the engine: [cbsa.md](cbsa.md).

Two rows are history: READACCT and COACTUPC were rewritten on CardDemo's shared classes on 2026-12-31. Today's sizes and proofs
are in [carddemo.md](carddemo.md).

The TRANTYPE row is not like for like: the job has no det port, so its other side is the control-card interpreter
`cobolrt/job/Idcams.java`, which handles far more than these three cards. Its evidence is also lower than the rows
above it ([its README](../../tests/java_targets/carddemo-job-trantype/README.md)).

Target vs det port (P2 Java-like profile: `--style structured --typed --groups --idiomatic`), measured with
`java_likeness_score.code_markers` after its fix in #10899. "Runtime calls" in a target are all at the boundary
(record codecs, CICS adapter, SYSOUT); the rules classes have none.

Each target has three layers: domain records and rules with no cobolrt (`customer/`, `account/`), a thin adapter
for CICS / Db2 / files, and record codecs at the boundary. Each keeps the det port's public entry, so the same
harness drives both.

## What we learned

**How far.** The project shell is close: the forge already scaffolds a Spring project. Readable method-level Java
is either weeks of mechanical det stages or, as the targets showed, an LLM cleanup pass over the proven port; domain
design (names, where class boundaries go) is the cleanup pass's strength and det's weakness. This is why the plan
below puts the LLM pass at the centre.

**Control flow is not the main gap.** READACCT has no GO TO. On GenApp the `jumps` prototype removed the
dispatcher without changing size or runtime-call density. The bulk of the gap is data representation (typed records
instead of byte storage) and recurring house idioms.

**The biggest single piece is separating rules from I/O.** In all three targets the rules read and write domain
fields only, and every EXEC CICS / EXEC SQL / file verb sits behind a small interface whose adapter keeps the exact
command. The `ports` stage scaffolds those interfaces (#10906); the rules still work on the det data items.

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

**Screen programs gain the most.** COACTUPC's det port carries each value through the map, the working-storage item
and the COMMAREA bytes; decoding once at the boundary removes most of the lines. Its repeated edit paragraphs fold to
one method per field shape ([stage map](../../tests/java_targets/carddemo-acctupdate/README.md)).

## Prototype stages so far

| stage | switch | result |
|---|---|---|
| REDEFINES record variants | `variants` | MIXED: 13/13 proved; typed share 0.277 → 0.585, but lines +20% and runtime calls +15% (plumbing). Pivot: #10905. Slice 1 (#10905): `release<Family>()` only where the bytes used overlap a typed item of some view; after it 13/13 still proved, typed share 0.586, 861 view switches, 70.84 runtime calls per 100 lines over 42,650 lines (no before-run of the same sample was taken, so no delta is claimed). Slice 2: SEND MAP FROM a variant view makes that view current and reads its typed fields; over 5 SEND MAP programs (translate only) one `release` fewer each, runtime calls per 100 lines 78.17 → 76.54, typed share unchanged. Slice 6: RECEIVE MAP INTO a variant view assigns its typed text and length fields and makes that view current, with no `release` (a JUSTIFY field is placed in its bytes, then read back); the 9 spot cases whose output changed all proved, one `release` fewer each, runtime calls per 100 lines 76.92 → 75.51, lines +1%, typed share unchanged. It keeps the release where INTO is not a whole view, a typed map subfield is a number, a byte subfield overlaps a typed item of the view, or another operand of the command uses the family. Item 2, partial (#10905): each view is now a class under its family's `sealed interface`, holding its own typed fields with `decode()` / `encode()` in place of the `int` switch (mutable classes, not records: a MOVE sets one field and the bytes no field names must be kept). 15/15 proved with the switch on, typed share 0.264 → 0.606 over that sample (switch off → on); against the previous `variants` output (translate only, the 14 cases both translated) view switches and typed fields are unchanged and there are about 20 more lines per program with a view family: a shape change, not a smaller one Slice 5: a view no statement writes a typed field of (initialState's VALUEs aside) is a Java record, decoded whole by one call; its encode() writes nothing. 5 such views over the 13 spot cases (translate only: typed share unchanged, 861 view switches unchanged, 196 lines fewer). Written views stay classes: a MOVE sets one field. `RecordCodec` (#10837) is not used: its encode() blanks the bytes no field names. |
| GO TO exits, HANDLE ABEND / CONDITION exits | `jumps` (promoted, default of `structured`, #10901) | BETTER: dispatcher programs 62 → 30 of 244; full 313/313 proved (all four shapes: 315/315 below) |
| forward skips (labelled block break) | `jumps` (promoted, default of `structured`, #10901) | 13/13 proved; CardDemo THRU-EXIT skips lowered |
| ending jumps (GO TO into a path that ends the task) | `jumps` (promoted, default of `structured`, #10901) | 30/30 of the still-dispatching cases proved; 27 → 26 |
| GO TO out of a nested PERFORM (`Leave` caught at the outer PERFORM, #10902) | `jumps` + `det/leaves.py` | a GO TO to the last paragraph (exit) or first (restart, a Db2 deadlock retry) of an outer active PERFORM range, proved static; also a GO TO a SECTION whose first paragraph ends the program is a tail call. COACTUPC, COCRDUPC, XFRFUN leave the dispatcher; the three proved |
| ports scaffold: every EXEC CICS command but flow control (`CicsPorts`), DL/I (`DliPorts`), MQI (`MqPorts`), EXEC SQL (`SqlPorts`), native OPEN / CLOSE / READ / WRITE / REWRITE (`FilePorts`) (#10906) | `ports` (promoted, default of `structured`, #10913) | each command is one call on a nested interface; the adapter (inner class) holds the exact command Java, a LINK stays a real `task.link`; a synced typed group is packed before the call and unpacked after it, and the tests of the outcome (WHENEVER, AT END) stay at the call site; where a condition leaves the method (`return`, or a HANDLE label's jump) the adapter takes the command and the dispatch stays at the call site; a command with nothing before that point stays inline (counted as skipped). Moving rules onto the ports is the cleanup pass (#10920) |
| status enums from 88-levels (#10907, slice 1) | `enums` (opt-in, companion only) | an elementary item with two or more plain-literal 88s (no range, figurative, hex, WHEN SET TO FALSE, overlap, OCCURS or REDEFINES) gets a nested `enum` in `<Service>Statuses.java`: one constant per 88 (the words every 88 shares are dropped), each with its literals, `matches` and `of`. The port is byte-identical with the switch on or off (test); the enums are not wired into the port yet, which is the cleanup pass's job under the proof (#10920, #10923). Domain records of 01 groups already come from `--idiomatic` (`build_record_dtos`). Not measured on the spot sample: a companion moves no likeness number. |
| file stores as Spring beans (#10913, slice 1) | `beans` + `det/beans.py` (promoted, default of `structured`, #10913) | a CICS service's VSAM stores move into a constructor-injected `<Name>FileStores` `@Component`; a text pass over the port. A store that reads program state stays in the service |
| inline single-use paragraphs (#10911) | `inline` (promoted, default of `structured`, #10911) | a paragraph covered by exactly one PERFORM (no THRU, not a SECTION, no GO TO / ALTER / ENTRY target) whose generated body never leaves its method (no `return`; a `break` / `continue` only for a loop or switch of its own), and that `runAll` cannot fall into (an earlier paragraph ends the task), is emitted at its call site under a `// NAME` comment (a block only when it declares a local); programs with HANDLE / Leave / skip / ALTER / loop-head plans are left alone. Proof: "Full proof with `inline` on" below. An inlined paragraph has no method and no `/** NAME. */` header; `paragraph_methods` maps it to the method that holds its `// NAME` marker. CardDemo READACCT (CBACT01C): methods 57 → 43, median 6 → 4, p90 23 → 8 lines, 809 → 755 code lines (`java_likeness_score.code_markers`); CardDemo signon: 35 → 31 methods, median 8 → 8. |
| house idioms (#10909, slice 1): CardDemo `9910-DISPLAY-IO-STATUS` | `idioms` (opt-in) + `det/house_idioms.py` | the paragraph that shows a file status as `NNNN` through a `TWO-BYTES-BINARY` / `TWO-BYTES-ALPHA` REDEFINES becomes one call to a private `fileStatusNnnn(byte[])` method, and the helper items (`TWO-BYTES-*`, `IO-STATUS-04*`: fields, storage, pack / unpack) go with it. A text pass over the finished port that matches the whole paragraph statement by statement (one differing statement or literal, or any other use of a helper item, leaves the program as translated). Numbers and proof: PR for #10909. Slice 2: the file-status check through `APPL-RESULT` (`MOVE 8`, the I/O, `IF status = '00'` 0 / `'10'` 16 / else 12, then `IF APPL-AOK` / `APPL-EOF`) becomes a test of the status itself and the flag goes, all checks of a program or none; the read loop's `IF END-OF-FILE = 'N'` guard goes where every assignment to the flag is a literal; `Z-DISPLAY-IO-STATUS` is taken like `9910-`. Over the 8 CardDemo batch programs, switch on before and after: 6001 → 5298 code lines, p90 method 22 → 18 lines (`java_likeness_score.code_markers`), 278 → 182 `if`. Slice 3: the file-error tail (`MOVE status TO IO-STATUS`, the display paragraph, the abend paragraph) becomes one call, `abendWithFileStatus(status)`, and the site's own `DISPLAY` stays; 85 sites in the 8 programs, 5354 → 5026 code lines. The pass reads the Java before `--idiomatic`, so it matches `Cobol.move(..)`, not `putRaw`. Slice 4: the incident report (`WRITE-ERROR-MESSAGE`), whose three `LINK`s to the error-queue program each expand to the same block, calls one helper, `linkErrorQueue(link, writeBack)`, three times; the paragraph's own `MOVE`s stay, and so does each arm's port. It takes the no-`HANDLE` form only, one paragraph a program. 20 `GenApp` programs and 21 of the health programs built on it, 23 code lines each (counted as non-blank, non-comment, non-import lines): 33075 → 32132. Slice 5, the known routine: CardDemo's assembler date routine, called with the literal type `'2'` for input and output, is `outDate = compactDate(inDate, outDate)` on the typed fields; the record's pack / unpack around the call goes. Any other type, layout or use of the record leaves the call to the runtime's `Cobdatft`. One burned program calls it (`CBACT01C`). Slice 6, the checked `LINK`: what follows every `LINK` of a program without `HANDLE` (abended or ended, `EIBRESP` and `EIBRESP2`, a condition no handler takes) is one method, `linkReturned(reply)`, where a program has two or more; a site's `try` / `finally` write-back stays around the call, and `linkErrorQueue` calls it too. 66 of 414 cases move (36 distinct services, 130 calls): 38223 → 37449 code lines. The LE `CEE*` calls in burned programs need no substitution: each is already one runtime call, a throw (`CEE3ABD`), or a condition service modelled as assumed (#11114). Not yet: typed forms for the LE results |
| unread state dropped (#10900) | `lean` (promoted, default of `structured`, #10900) + `det/lean.py` | paragraphs after one that ends the program, private methods nothing calls, items only ever written (with their stores), and storages with no view left. 16 CBSA / GenApp service programs: code lines 43,467 → 36,902 (−15%), runtime calls 17,184 → 16,514. A paragraph left out is named in a comment in `runAll` and in `stats["unreached_paragraphs"]`. It changes no logic, and it drops typed items first, so the typed share falls (0.64 → 0.47) |
| typed COMMAREA text (#10900) | `linkage` (promoted, default of `structured`, #10900) | DFHCOMMAREA's PIC X items are `String` fields, loaded when the task starts and written back when it ends; not when its address is taken, it is redefined, or it is one item. An exact-length COMMAREA still stops a use past it by name. UPDCUST: runtime calls in the paragraphs 65 → 21 (whole class 235 → 167 with `lean`). It does not carry over: the 16 programs' paragraphs fall 3,602 → 3,425, and their lines rise 2% over `lean` alone. Counted over the 35 service classes, 45% of the runtime calls are the code that converts between bytes and fields (`pack_` / `unpack_`, `in_` / `fill_`), 29% the paragraphs: the records' generated classes have to carry that conversion next |
| INITIALIZE by assignment, no byte round trips (#10900) | `carry` (promoted, default of `structured`, #10900) + `lean` | INITIALIZE of a group sets its typed items by assignment and only its other items' bytes (not where a REDEFINES alias, a variant family or a typed item of another layout shares them). `lean` also drops an item that is only copied out of its bytes and back. With `lean,linkage`, the 16 services' runtime calls 10,269 → 7,942; in their paragraphs 3,425 → 2,354 |
| a DTO converts itself (#10900) | `classes` (promoted, default of `structured`, #10900) | the COMMAREA conversions (`in_` / `fill_` / `out_`) use the generated class's `toRecord` / `readRecord` / `fromRecord`; a class without them (a table, a nested part, PL/I) keeps the field-by-field code, and so does one with a binary item under TRUNC(OPT), whose load stops on a value past the PICTURE. Calls in those conversions 1,920 → 328 over the 35 service classes. All four switches against none, 16 services: lines 20,692 → 15,295 (−26%), runtime calls 10,614 → 6,881 (−35%), in the paragraphs 3,602 → 2,354 (−35%). Proved: those 16 and the 13-case sample. Use a new `java_spot.py --root` after a generator change: a root keeps the project it first generated |
| INITIALIZE of a record as one call (#12841) | `initcall` (promoted, default of `structured`, #12841) | A plain INITIALIZE of one record that takes five lines or more is `initializeName();`, and one private method per distinct body holds the statements. The statements and their runtime calls are moved, not removed |
| CICS status block (DFHEIBLK) as plain fields (#12842) | `eib` (promoted, default of `structured`, #12842) | lifts DFHEIBLK fields (`EIBRESP`, `EIBRESP2`, `EIBCALEN`, `EIBTRNID`, `EIBTRMID`, `EIBDS`, `EIBREQID`, `EIBTIME`, `EIBDATE`, `EIBTASKN`, etc.) to plain `long` / `String` / `BigDecimal` fields; keeps `EIBRCODE` (raw 6-byte `putRaw`) and `EIBAID` (compared to byte-backed `DFHAID` constants) as byte `Field`s, and keeps the whole block as bytes when its address is taken (`ADDRESS EIB` / `ADDRESS OF DFHEIBLK`), it is redefined, or a `CALL` passes `DFHEIBLK`. Measured across 129 distinct programs (CardDemo, AsyncCC, CBSA, GenApp, Mortgage, zECS): code lines 128,620 → 126,539 (−1.6%), all runtime calls 29,656 → 25,258 (−14.8%), paragraph runtime calls 13,981 → 11,368 (−18.7%). Proved: 119/119 local non-Db2 equivalence cases green; Db2 / crucible cases verified in CI. |

What still holds the dispatcher: no program for HANDLE AID / PUSH-POP HANDLE any more (#10960, #10903; the last HANDLE
residue, a label whose path is a PERFORM of a paragraph that RETURNs, is taken too). Measured 2026-12-16 with
`det_dispatch_reasons.py` over all 325 equivalence cases (translate only): all 25 CardDemo, CBSA, GenApp, DBB, Health and
zECS programs with a HANDLE ABEND / CONDITION / AID or PUSH / POP HANDLE have no dispatcher. The one program that
still has one is the crucible's `HCQREAD` (two GO TOs, no HANDLE reason). The shapes `handle_exits` still refuses (a
label that names no paragraph, or whose path can reach a PERFORM range's end) occur in none of them.
A recursive PERFORM is structured (#10904 slice 3): each PERFORM is counted (`enterPerform` / `exitPerform`) so the
port stops at the same 255 as the dispatcher (register C20). It still dispatches when the program also has a GO TO, ALTER
or HANDLE, or when control can pass the end of an outer PERFORM range from inside a nested one.
A GO TO DEPENDING whose every target returns, ends the task or is a terminal paragraph is a structured `switch` (#10904
slice 1); one with a target that comes back still dispatches.
ALTER (a `switch` on the altered target), a GO TO to its own paragraph and a GO TO loop head whose arms all come back
(`while (true)`) are structured too (slice 2, CBSTM03A).

## The Spring wiring is the default (#10913)

`beans` and `ports` are on wherever `--style structured` is asked for, as are `inline` (#10911; `-inline` keeps
every paragraph a method) and `lean`, `linkage`, `carry`, `classes` (#10900). `GITGALAXY_DET_PROTO=-beans` leaves the
services unwired; `-ports` also drops the port interfaces (`-beans,-ports` is the shape before the promotion). The
dispatch style is translated as before, forged DFSORT sort steps included, since they are translated in that style.
`DatasetResolver` and `application.yml` belong to the project, not to one style, so they read the configured
datasets unless `-beans` is set.

The likeness scores above and the full proof of the pre-wiring shape were measured before these promotions. To repeat
them on current main, set `GITGALAXY_DET_PROTO=-beans,-ports,-inline`.

## CICS task factory (`beans`, #10913 slice 2)

A CICS service takes a `CicsTaskFactory` bean: its facades get the task region from it, and with `ports` it binds each
task's `CicsPorts`. The adapter stays an inner class (it reads the program's storage; typed records first, #10920).

## SQL, file, DL/I and MQ ports (`beans` with `ports`, #10913 slices 4 and 5)

A batch, called, CICS or forged DFSORT step service with `SqlPorts`, `FilePorts`, `DliPorts` or `MqPorts` takes a
`PortsFactory` bean, and binds each interface to its own adapter through it. Replace the bean to wrap a program's calls.
The adapters stay inner classes (#10920).

## Datasets in application.yml (`beans`, #10913 slice 3)

Under `beans`, the generated `application.yml` lists `gitgalaxy.datasets.names`: each flat dataset the estate's JCL names,
mapped to itself. `DatasetResolver` reads the map through an `@Autowired` setter, so a location is changed in
configuration, not in generated Java. A relative value is under `gitgalaxy.datasets.directory`; an absolute one is used
as it is. Temporaries, referbacks, names with an unresolved symbol, generation groups and load libraries are not listed,
and a generation of a group given a configured location is refused by name. A VSAM dataset is served from its
repository, so its entry changes nothing for the reads and writes that go there.

Proof (burned CardDemo): the generated POSTTRAN and INTCALC jobs equal the COBOL chain with the switch on. With
`DALYTRAN.PS` pointed elsewhere in the `yml`, POSTTRAN differs, so the configured value is what the job reads.

Still open: relocating generation groups; file paths for CICS TD queues; a harness that constructs `DatasetResolver`
by hand (`equivalence_forged_spring.py`, the warm mutant path) does not apply the map.

## Likeness score after the `jumps` promotion (measured 2026-12-12, #10901)

All 244 programs of the equivalence cases (one case each), translated only, Java-like profile, `GITGALAXY_DET_PROTO`
unset. No translate errors and no holes in any snapshot. One scorer (commit 71fbb591ec) measured all three.

| measure | before (c15abf38a0) | promotion only (fc27c2fa56, #10957) | main (71fbb591ec) |
|---|---|---|---|
| programs with a paragraph dispatcher | 62 | 11 | 4 |
| dispatch markers / 100 lines | 1.19 | 0.29 | 0.086 |
| code lines | 336,877 | 335,434 | 323,795 |
| runtime calls / 100 lines | 48.50 | 48.71 | 49.68 |
| byte-backed field share, as the scorer prints it | 0.601 | 0.626 | 0.632 |
| byte-backed field share, fields only | 0.638 | 0.640 | 0.640 |
| method lines, p90 | 53 | 52 | 41 |
| methods over 60 lines | 9.3% | 9.2% | 6.7% |
| nativeness against java-spring-boot | 0.395 | 0.396 | 0.398 |
| code-fit z, mean | 0.425 | 0.425 | 0.416 |

- **`jumps` removes the dispatcher and little else.** 51 fewer programs need it, but nativeness, size and runtime
  calls barely move. Runtime calls per 100 lines rise because lines fall while the number of calls stays about the same.
- The main column also carries every stage merged after the promotion (#10902 among them); its changes are not all
  from `jumps`. The four programs still dispatching are COACCT01, CODATE01, COPAUA0C and HCQREAD.
- **The scorer's byte-backed share overstates the rise.** Its typed-field pattern also matches methods such as
  `private int p5()`, so removing a dispatcher removes "typed fields". The "fields only" row counts declarations that
  end in `=` or `;`.
- A port's directory also holds the services of the programs it calls, so a shared callee is counted once per caller
  in every column except the dispatcher row (distinct services).
- Check: `java_spot.py` on its 13-case sample at 71fbb591ec, 13/13 proved.

How to repeat it (for an older commit, run the first two steps in an export of that commit):

```sh
P="--style structured --typed --groups --idiomatic"
python tests/tools/det_port.py run $CASES --work W --translate-only $P   # CASES: one case name per program
for c in $CASES; do mkdir -p T/$c && cp -r W/$c/port/service/. T/$c/; done
echo "[{\"name\": \"main\", \"dir\": \"$PWD/T\"}]" > manifest.json
python tests/tools/java_likeness_score.py --manifest manifest.json --out OUT   # OUT/scores.json
grep -rl 'protected int run(int i)' T | xargs -n1 basename | sort -u | wc -l  # programs with a dispatcher
python tests/tools/java_spot.py --root S --label main --jobs 2                 # the spot proof
```

## Full proof of the Java-like profile with all four `jumps` shapes (2026-12-13, #10901)

**315/315 cases proved** at main 5d763da93f: every `tests/equivalence/*/case.json`, profile `--style structured
--typed --groups --idiomatic`, `--faults all` (main run, fault runs and SQL fault runs), `GITGALAXY_DET_PROTO` unset.
No case skipped, unproved or with a hole (56,066 of 56,066 statements translated, counted per case). One service in
these ports still has a paragraph dispatcher: `HcqreadService`.

- The oracle is GnuCOBOL plus our CICS stubs (Db2 cases: a real Db2), not z/OS.
- Cost on the 12-thread box: 16 batches of about 20 cases, `--jobs 2`, 65 minutes wall (6,556 s of proof time).
- `det_port.py run` writes `summary.json` only when it ends, so batch it and keep each batch's file to resume:

```sh
eval "$(python tests/tools/equivalence_env.py --shell)"
P="--style structured --typed --groups --idiomatic --faults all"
# per batch of about 20 case names (`det_port.all_cases()`, dealt longest first with `det_port.proof_order`):
tests/tools/box/heavy-run.sh python tests/tools/det_port.py run $BATCH --work W --jobs 2 $P
cp W/summary.json results/$N.json   # checkpoint; a case is proved when its row has "proved": true
```

## Full proof with `lean`, `linkage`, `carry` and `classes` on (2027-01-01, #10900)

On the Java-like profile, every equivalence case: **453 of 453 proved** (116 with a real Db2). The first run proved 447. The
six others (five GenApp menus, Health's HCP1PL01) were one fault of `carry`: INITIALIZE of an area with one REDEFINES
layout per request left the other layouts' typed fields at their old values, and the next pack wrote them back. `carry` now
leaves such a group to the earlier code. That moved the Java of 11 cases, and all 11 were proved again; the other 442 are
byte for byte what the first run proved. The oracle is GnuCOBOL plus our stubs, not z/OS.

The 16 CBSA / GenApp services, none of the four against all: code lines 20,692 → 15,295 (−26%), runtime calls 10,614 →
6,881 (−35%), in the paragraphs 3,602 → 2,354 (−35%). `GITGALAXY_DET_PROTO=-lean,-linkage,-carry,-classes` is the shape
before.

## INITIALIZE as one call (2027-01-01, #12841)

`initcall` lifts the statements of a plain INITIALIZE of one record into a private method. REPLACING, subscripted and
reference-modified targets, tables and blocks under five lines stay in the paragraph, and FILLER and REDEFINES items are
left alone as before. A synced group's pack and unpack calls stay in the paragraph, around the call.

Measured on 738 distinct programs of the 453 det cases, switch off and on:

| | off | on |
|---|---|---|
| runtime calls in paragraph methods | 20,032 | 17,166 |
| lines in paragraph methods | 79,157 | 73,910 |
| runtime calls, whole service classes | 78,035 | 76,539 |
| lines, whole service classes | 305,627 | 303,791 |

This is code moved into helpers, not less runtime use: the whole-class drop is only identical bodies shared. Paragraph
calls fall in CardDemo (5,190 to 4,219), GenApp (2,470 to 1,656), Health (2,100 to 1,362), CBSA (6,872 to 6,539) and
estate-crucible level apps (1,557 to 1,547); async, MortgageApplication and zECS do not change. One side effect: a field
that only one paragraph used was a local of it, and stays a class field when the INITIALIZE that sets it is lifted.
All 453 det cases proved with the switch on (`proof_sweep.py --det-only --java-like --no-ratchet`).
`GITGALAXY_DET_PROTO=-initcall` gives the inline shape.

## Full proof with `inline` on (2026-12-22, #10911)

**The earlier `inline` proofs never built the stage.** It applies only in the `structured` style, and `proof_sweep.py`
translated in the default `dispatch` style: the "128 moved cases proved" and "59 Db2 cases proved" results were proofs
of ports without it. `det_port.py` now refuses a structured-only switch (`inline`, `idioms`) in another style, and
`proof_sweep.py --det-only --java-like --no-ratchet` proves the Java-like profile.

Measured on the Java-like profile (`--style structured --typed --groups --idiomatic`), every equivalence case:

| | |
|---|---|
| cases | 411 (114 with Db2) |
| ports the switch moves | **193, all proved** (59 of them Db2, on a real Db2) |
| ports it leaves identical | 218 |
| unproved cases | 13, all `cruc-gt-*` / `cruc-hc-*`, all among the 218; the same 13 fail with the switch off |
| moved port services, switch off → on | `void` / `boolean` methods 9,491 → 8,771; code lines 314,215 → 311,759 |

On the moved Db2 ports the typed share is unchanged (0.502). The one drop in typed fields (`mortgage-cmort`, 50 → 46)
is four fields that became locals of the merged method. The oracle is GnuCOBOL plus our stubs, not z/OS.

The 13 failures are a fault of the profile, not of this stage: values arrive blank in the Java (ASSIGN, web and channel
fields). `cruc-gt-read` proves under `dispatch`, `structured`, `--typed` and `--groups`, and differs under
`--idiomatic` alone; the other 12 are not isolated.

**`inline` is now a default of the `structured` style** (`_PROMOTED`, #10911; `-inline` turns it off). No CI sweep
proves the `structured` style, so a later regression shows only when someone runs `--java-like`.

Fresh proof with the default on (2026-12-22, `GITGALAXY_DET_PROTO` unset): 416 cases (114 with Db2), 399 proved, 17
unproved, all `cruc-gt-*` / `cruc-hc-*`. All 17 also fail with `-inline`, so the stage causes none of them. Four of
them were not among the 13 above: `cruc-gt-web-converse-status`, `cruc-gt-web-send-doctoken`,
`cruc-gt-web-send-notfnd` and `cruc-gt-web-write-header`; their cause is not isolated.

### Plain `break` in the body's own loop (2026-12-22, #10911)

A paragraph is a whole Java method, so a `break` or `continue` that compiles there binds inside it and keeps that binding
at the call site, even inside the caller's loop. Before and after translations of all 415 cases with `inline` on: **44
ports change, all proved** (Java-like profile, Db2 included); the other 371 are identical.

## The model, and the plan (owner, 2026-12-11)

**Ugly but right is the valuable part.** The det port is proven, deterministic and auditable: the comparator and the
fallback. Readability comes from an **LLM cleanup pass, program by program, re-proved by the equivalence harness
after every change**. Evidence: models alone fail the proof (blind rehearsal 12-09: det 28/28, model + scaffold
1/12, bare model 0/12, #10581); Opus 5.5 cleaning up the det port with the harness reached proven, readable Java on
3/3 programs (#10920, the table above). That comparison is confounded (model and conditions changed together);
#10920 proposes a Sonnet/Opus × blind/cleanup 2×2 that also prices a program.

So the det side's job is to be **correct and LLM-ready**, not pretty. Epic #10900 holds the checklist:

- **A. The cleanup kit (highest):** #10921 a must-not-change contract emitted with every port (entry points,
  compared effects, byte-exact quirks, rulings); #10922 the cleanup brief and a one-command per-program proof with
  readable failure output and token / dollar logging; #10923 an estate-level shared domain package and naming
  glossary (the targets' biggest wins crossed program boundaries); #10920 the experiment.
- **B. Det scaffold the LLM builds on:** #10822 boundary decode, #10905 variants as Java records, #10906 port
  interfaces with adapters holding the exact commands, #10901 promote `jumps`, #10910 one COMMAREA helper, #10913
  Spring components, #10912 provably free cobolrt rewrites.
  #10822 progress: an elementary REDEFINES pair of one size, both views named, types one `X` item as a String (the
  redefined item, or the redefiner of a DISPLAY number); every other same-size view, unsigned or with 88s, is its synced
  alias (`pack_` before a use, `unpack_` after a write). An 88 on an alias or a synced group packs before its test. A
  pair with no `X` view, or with a signed DISPLAY view (reading it rewrites the sign byte), stays bytes, and so do
  the bytes under a signed DISPLAY alias of a group.
  The same pair at the 01 level (`01 SEED PIC X(16)` / `01 SEED-N REDEFINES SEED PIC 9(16)`) types the same way, when
  every named view of the family is a plain item of one size. 01 families of group views are the `variants` switch
  above, re-measured 2026-12-17 and still MIXED, so not promoted (13 spot cases, translate only, no proof: typed share
  0.304 → 0.603, lines +20%, runtime calls per 100 lines +11%). Under the switch, a program entered by CALL types no
  LOCAL-STORAGE view family.
  A condition that only reads a typed item's characters (part of a text item compared, or a class test such as
  `IS NUMERIC`) reads its value and keeps it typed (2026-12-27, 443 cases: typed 13,191 → 13,228; demoted by `IF`
  55 → 19 items). A numeric literal compared with part of an item still reads the bytes.
  `det_typed_report.py` splits the items left bytes in a record with `REDEFINES` by overlay (2026-12-26, 439 cases:
  1,547 items, 1,197 of them in a view no statement names). No shape left is both large and safe: letting a named `X`
  item of a two-group union through where the other view names nothing over its bytes typed 9 more, so it was not done.
  The items of a view no statement names have no byte `Field` (it is dropped as unused), so under `--typed --groups`
  they are declared as typed fields (owner 2026-12-26: they count toward the typed-fields goal). A declaration only:
  nothing packs or unpacks it, and the bytes stay the other view's. `det_typed_report.py` says how many of the typed
  items these are. Left out: BMS symbolic maps, `OCCURS`, `FILLER`, `JUSTIFIED`, duplicated names.
  `STRING` / `UNSTRING` receivers stay typed: a typed `X` item (reference-modified too, or a plain alias of one) as
  `INTO` or `DELIMITER IN`, and a typed `X` or number as `POINTER`, `TALLYING IN` or `COUNT IN`, is packed as the call's
  operand and unpacked right after it, before `ON OVERFLOW`. A typed number that receives text stays bytes.
  A group whose only `REDEFINES` is an `OCCURS` table over plain `DISPLAY` text types the holder and keeps the table as a
  view of its bytes (CBSA BANKDATA `WS-WEEKDAYS`). Measured, translate only: 90 of 369 case ports move.
  The same `receiver` keeps typed items typed as the `INSPECT` target and counters, the SQL `INTO` host, length and
  indicator items, and the written arguments of a library (`CEE...`) or sibling `CALL`: packed as the operand, unpacked
  right after the call. Measured, translate only: 67 of 370 case ports move. A typed number passed to a library
  `CALL` stays bytes (the library may write non-numeric bytes); CICS `INTO` is a later slice.
  The `UNSTRING` sending item and `DELIMITED BY` items stay typed too (packed as the operand, never unpacked: they
  are only read; an item that is also a receiver of the same statement stays bytes), and so does a `PERFORM VARYING`
  variable (initialised, stepped and tested typed). Not typed yet: a `MOVE` of a typed DISPLAY number to a typed
  binary item (so `VARYING bin FROM disp` stays bytes).
  A literal or figurative `MOVE` whose result is fixed at translation keeps the receiver typed: any literal or
  figurative constant into `X(start:length)` of a typed `X` item, an integer literal into a typed `X` item (its
  digits, as text), and an all-digit nonnumeric literal or `ALL '9'` into a typed unsigned integer (the low-order
  digits). Spaces, `HIGH-VALUE`, non-digit text and signed or scaled receivers stay bytes.
  A literal of digits (or `ALL` of digits) moved to a group keeps the unsigned numbers under it typed. The other
  MOVE demotions were sorted by shape (2026-12-26): 266 items were demoted by MOVE alone, 120 in an elementary move
  and 146 under a group move. This proof takes 4 (HCMADB02). The other senders are data from outside the program
  (screen, file, database, commarea, IMS), which nothing proves to be digits or free of a negative zero.
  A write that can transfer control (a HANDLE exit, RETURN, XCTL, a jump, `break`, `continue`) no longer keeps a
  group's typed text items bytes: the statement is in `try { } finally { unpack_X(); }`. A statement with phrases of
  its own and a typed number in a written group still do.
  DISPLAY of a typed number (`NUM` or `BIN`, not sign-separate, sign-leading or P-scaled) is `Cobol.displayNumber(value,
  digits, scale, signed, CS)`, the PICTURE's zoned digits with the sign overpunched, from the value: the item stays
  typed, where it used to fall back to bytes. Measured over the burned estates before the change: DISPLAY of a typed
  BIN or NUM was the largest same-mechanism lift violation after a written group's typed NUM (`WS-RESP-CD S9(4) COMP`
  141 times, `SQLCODE-DISPLAY` 34; counts are per translate attempt, so inflated).
  An alphanumeric sender into a typed unsigned integer is typed where a class test proves its bytes are digits
  (`det/screen_digits.py`): the ELSE of `x NOT NUMERIC`, also read through NOT / AND / OR, the later branches of
  `EVALUATE TRUE`, and a MOVE that also sends to non-numeric receivers. Measured, translate only, on the 161 programs
  the before and after reports share: CBSA BNK1UAC gains 6 typed items, the others do not change.
  The same proof reads digits the system wrote, with no class test: `FUNCTION CURRENT-DATE` (21 characters, digits
  except the 17th, the GMT offset's sign), EXEC CICS FORMATTIME, and a copy of those, also out of a reference-modified
  group (`MOVE WS-CURRENT-DATE-DATA (1:8) TO WS-CURRENT-DATE-9`). A whole group moved to a number is a byte copy and
  is not read this way. Measured over 439 cases: CBSA BANKDATA and CRECUST each gain one typed item
  (`WS-CURRENT-DATE-9`), no other program changes. Still bytes: unguarded file, database or commarea data, the sign
  byte of CURRENT-DATE, and programs the flow refuses.
  Lifting the flow's refusals was measured (2026-12-26) before any was built, with a deliberately unsound flow: a
  statement it cannot follow was passed over and every fact kept. Over 439 cases one program changes: CardDemo
  COPAUA0C would gain `WS-CUR-TIME-N6` and `WS-YYDDD` (its refusal is a recursive PERFORM of `9500-LOG-ERROR`), and
  the same run loses `WS-CUR-DATE-X6`. No program gains from following GO TO, so it was not built. CardDemo COCRDUPC
  and COACTUPC refuse on a GO TO out of the performed range, COCRDLIC on a PERFORM VARYING that touches an 88 flag,
  COADM01C on EXEC CICS HANDLE CONDITION and COPAUS1C on SEARCH ALL; none of them gains a typed item either way.
  #10912 progress: under `--idiomatic`, (in)equality of an elementary `PIC X` item with a literal, SPACES, ZEROS or
  LOW-VALUES is `Cobol.text(item, CS).equals(...)`, the value padded or repeated to the item's width; of two `PIC X` items of one width it is
  `java.util.Arrays.equals` on their bytes (a lifted `String` operand keeps the runtime). SPACES and LOW-VALUES
  equality on any other operand (a group, a subscript, a reference modification, a zoned number) is
  `Cobol.text(operand, CS).matches(...)`; an ordering keeps the runtime. Literal equality on those operands is the
  same `equals` where the width is fixed (a subscript, a reference modification of constant length, a `--groups`
  helper); a numeric comparison, a longer literal and a collating sequence keep the runtime.
  A MOVE between alphanumeric, alphabetic or group operands (declared or inline `Field` views) of equal fixed width, or
  from a wider sender into a left-aligned receiver, is `b.putRaw(a.raw())`; from a shorter sender into one,
  `b.putRaw(spacePadded(a.raw(), W))`; a MOVE of a printable ASCII literal or SPACES, ZEROS, LOW-VALUES, QUOTES or
  HIGH-VALUES into such a receiver fills it with `putRaw` too (#10912). Unequal widths into a JUSTIFIED RIGHT receiver,
  a numeric or edited item on either side, non-ASCII / escaped literals and HIGH-VALUES under a PROGRAM COLLATING
  SEQUENCE keep the runtime.
  A MOVE of a typed `String` item (or a null-safe String getter) into a plain alphanumeric item or view is
  `b.putRaw(Cobol.fixedBytes(text, W, CS))`: the one runtime helper this pass adds, which encodes, cuts and
  space-pads as `Cobol.move(String, ...)` does (#10912).
- **C. Cleanup-pass work** (det only if it falls out cheaply): #10907 domain records and enums, #10908
  constructors and lists, #10909 house idioms, #10911 inlining, #10915 naming and class boundaries.
- **D. Det control-flow tail (low):** #10902, #10903, #10904 — the cleanup pass can restructure these under the proof.
- **E. Calibrate and measure:** #10914 more programs as cleanup-arm runs, #10916, #10917.

**The safety rail is the tests.** A cleanup can change behaviour wherever a mutant survives and still "prove", so
scenario and mutation strength (L5, #9630) are what this model rests on.

## Where things live

- Targets: `tests/java_targets/<case>/` (README: layout, comparison, prove steps, stage mapping).
- CardDemo, 24 programs side by side: [carddemo.md](carddemo.md).
- Prototype switches: `det/program.py` `proto()`; unit tests `tests/cobol_mainframe/test_det_proto_jumps.py`.
- Spot loop: `tests/tools/java_spot.py`, cases `tests/tools/java_spot_cases.txt`.
- Score: `tests/tools/java_likeness_score.py`.
- Skills: `.claude/skills/java-target/`, `.claude/skills/java-proto-loop/`; workflow `.claude/workflows/java-targets.js`.

## The must-not-change contract (#10921)

`det_port.py run --emit-contract` writes, per translated program, `port/contract/<Service>.json` and `.md`: what an LLM
cleanup (#10920) must keep. Built by `det/contract.py` from the service class and the COBOL source:

- **entry points**: the service's public method signatures (`runTask`, `handleLink`, `runBatch`, ...);
- **records**: the LINKAGE records the idiomatic passes made, with their COBOL offsets and lengths;
- **effects**, each with its COBOL line: EXEC CICS commands with every option (and which options the cases compare),
  EXEC SQL statements with their host variables, EXEC DLI commands, CALL statements (literal or identifier target, USING
  arguments with their BY modes, RETURNING, its condition phrases), FILE-CONTROL files, DISPLAY (SYSOUT), ACCEPT (the
  item and its FROM source, such as SYSIN, DATE, DAY or TIME), CANCEL (one per program named) and FUNCTION CURRENT-DATE
  (a clock read), the file verbs (OPEN and CLOSE one per file, with the open mode; READ, WRITE, REWRITE, DELETE, START,
  each with the condition phrases it writes: AT END, NOT AT END, INVALID KEY, NOT INVALID KEY, AT END-OF-PAGE),
  SORT / MERGE with their keys, files and procedures and their RELEASE / RETURN (not an in-memory table SORT), how the
  program ends (STOP RUN, GOBACK, EXIT PROGRAM; STOP literal as an operator message) and every statement that names
  RETURN-CODE; no COBOL statement is read from an Assembler source. Effects are read from the program as the translator expands it, so those inside COPY and SQL INCLUDE members are listed, with the member's file
  and line (an Assembler source is read as written);
- **quirks**: byte-exact behaviour to reproduce on purpose, each with its COBOL line and a case that compares it,
  curated in `tests/equivalence/contract/quirks.json`. A quoted line that no longer matches the source stops the run;
- **rulings**: the owner rulings that apply to the program, from `tests/equivalence/contract/rulings.json`;
- **SQL host variables**: each one's PIC, usage and bytes, VARCHAR pairs and host structures, as the translator
  resolved it through the program's copybooks and SQL INCLUDEs;
- **facade and COMMAREA DTOs**: every `dto/contract` class the service names, with nested parts: per property the
  COBOL name, PIC, IBM offset and bytes. A DTO or host variable that cannot be laid out is listed with the reason.

- **file records**: each FILE-CONTROL file's organization and keys (the FILE-CONTROL effect lists its FILE STATUS items), and every 01 of its FD / SD with each field's
  offset, bytes, PIC, usage, OCCURS and REDEFINES (FILLER included); a file with no FD record is listed with the reason;
- **VSAM entities**: each `entity/vsam` class (and key class) the service names, with its record length and per field the
  COBOL name, PIC, offset, bytes and Java property;
- **BMS screens**: each `dto/screen` view model the service names: mapset, map, and each named field's position, length,
  attributes, OCCURS, JUSTIFY, INITIAL and Java property.

- **Implicit program end** (schema 10): an `end` effect marked `implicit` at the last statement of the PROCEDURE DIVISION
  when control can fall off it (the last statement is not GOBACK, STOP RUN, EXIT PROGRAM or an EXEC CICS RETURN, XCTL or ABEND).

- **Assembler file macros** (schema 11): OPEN and CLOSE (one effect per DCB, OPEN with its mode), GET and PUT (with the record
  operand) of an Assembler source, each with the DDNAME, EODAD and SYNAD of a DCB written in the same source. A macro the
  reader cannot split (execute form `MF=`) is listed whole as `unparsed`.
- **Assembler calls, service macros and expansion** (schema 12): CALL and the program macros (LINK, XCTL, LOAD, DELETE,
  ATTACH; the program named, or the register it is taken from), WTO / WTOR / WTL, STIMER / STIMERM / TIME, ABEND,
  ENQ / DEQ and READ / WRITE, each with its operands as written. EXEC CICS / SQL / DLI are read with no END-EXEC, as
  Assembler writes them (before schema 12 none of them was listed). `COPY` members and user macros found in the source's
  directory and the case's copy directories are expanded, and their effects carry the invocation line and the member's
  file. What cannot be expanded (a missing COPY member, conditional assembly that holds an effect, the execute form
  `MF=`) is listed as unparsed.
- **Assembler file attributes and program end** (schema 13): each file effect carries the DDNAME, DSORG, RECFM, LRECL,
  BLKSIZE, MACRF, EODAD, SYNAD and EXLST its DCB states; BLKSIZE, EODAD and SYNAD of the DCBE it names take precedence
  (IBM, DFSMS Macro Instructions for Data Sets, SC23-6852). An attribute left to JCL or the data set label is not listed.
  An `end` effect is a branch to register 14 (`BR`, `BCR`, the conditional forms, `BSM 0,14`), `RETURN` or `DFHEIRET`.
  A source that calls its own labels with `BAS 14` (zECS) returns from them the same way, so each such branch says it may
  be an internal subroutine's return. Where a program has an end, every instruction that sets register 15 (the return
  code) is listed as written; the list is textual, not by flow.

- **Nothing is dropped in silence** (schema 16): an operation that is no macro in the searched directories and no
  instruction, directive or storage macro the reader knows is listed as not recognised (IBM system macros with an
  effect the reader does not model, such as `ESTAE`, are among them). `AIF` / `AGO` outside a macro definition is listed
  as conditional assembly that is not evaluated: statements around it may not be assembled. An OPEN, CLOSE, GET or PUT
  that takes its DCB from a register carries `dcb` and that DCB's attributes (schema 21) when every path that reaches it
  loads the same DCB with `LA` / `LAY`, or copies it from a register that does (`LR`, `LTR`, `LGR`). Values follow
  fall-through and branches, and go into a subroutine called with `BAL` / `BAS` but not back from it. Nothing is known
  at a label named other than as a branch target (an `EODAD` exit, `A(label)`, `LA`, `ENTRY`), after a call, or after
  an operation not known to leave the register alone. `GET`, `PUT`, `OPEN`, `CLOSE`, `WTO` and `WTL` lose registers 0, 1,
  14 and 15. A branch whose target is not one label (`B 4(14)`, a branch
  table) makes every label unknown. No `dcb` is given when a COPY member or macro is unread or an address is written as
  an offset (`*+8`). Failing that, a GET or PUT carries `candidates` when `LA` of a DCB is all that sets that register.
  A locate-mode GET or PUT says register 1 holds the record's address.

- **CALL phrases, dynamic names, the clock** (schema 14): `conditions` lists every phrase the CALL writes at its own
  level (ON and NOT ON, EXCEPTION or OVERFLOW). A dynamic CALL or CANCEL target that is a plain data name carries
  `candidates`, the names its VALUE and the MOVEd literals give it; others are possible (tables, group moves). A bare
  `CURRENT-DATE` is a clock read only when REPOSITORY declares it `INTRINSIC`.

`java_cleanup.py prove` checks a cleaned port against the contract: a public entry point the cleaned service no longer
declares fails the run, and quirks compared by another case are named.

- **One contract per program** (schema 15): a source that holds several programs (nested or batch-compiled) gets a
  contract for each service translated from it, named by `program`, with only that program's effects, files, CALL
  candidates and curated quirks. A sibling that no program CALLs has no service and so no contract.

- **Dynamic CALL targets** (schema 17): where the translator can tell every name the identifier holds when the CALL runs
  (`det/dyncall.py`: the MOVE that reaches it, else the VALUE and every MOVEd literal, a VALUE table under REDEFINES
  included), the CALL carries `targets`, the whole list, instead of `candidates`. Any other write (STRING, a group or
  unknown MOVE, the item passed to a CALL, a computed subscript) keeps `candidates`. CANCEL and CICS LINK / XCTL
  `PROGRAM(data-name)` have no `targets`.

Not yet in it: IMS segment, MQ message and TS / TD queue or container record layouts.
- The archetype mix in `tests/tools/java_likeness_score.py` reads an interface-only file (a companion Port) as "Interface Declarations Files" and reports the count as `interface_remapped`; the engine labels such a file "State Mutators" (#10916).
