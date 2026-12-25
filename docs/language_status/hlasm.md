---
description: "Snapshot written 2026-09-16 with the language's addition (#2503, under the legacy-mainframe"
---
# HLASM / IBM Z Assembly — Structural Signature Coverage

Snapshot written 2026-09-16 with the language's addition (#2503, under the legacy-mainframe
epic #2516). Source: `LANGUAGE_DEFINITIONS["hlasm"]` in
`gitgalaxy/standards/language_standards/languages/hlasm.py` and
`tests/extraction/languages/test_hlasm_strict.py`. Re-run the `language-status` skill's
data-gathering commands before trusting these numbers if this doc looks old relative to
`last_updated` below.

**Scope note:** HLASM is tree-sitter-blind to this repo's comparison tooling (the
jcl/cobol/bms/db2_sql position), and no ground-truth parser diff was run, so there is no §9.
The pinned language-crucible corpus carries no z/Architecture sources — its `.asm` files are
all genuinely x86/ARM (NASM test suite, bare-metal Raspberry Pi kernels) and must STAY
classified `assembly` through this change; that regression is pinned by the strict suite's
routing tests and the golden-master run. The rules were validated by the 185-case strict
suite and the keyword-rosetta `data/hlasm/` control shell (98 gate assertions), not yet by a
large real-file probe like pli's 1,560-file pass.

## 1. At a glance

| Field | Value |
|---|---|
| `_meta.status` | `production` |
| `_meta.target_version` | IBM High Level Assembler (HLASM) V1R6 for z/OS (z/Architecture) |
| `_meta.blueprint_version` | v6.3 |
| `_meta.last_updated` | 2026-09-16 |
| `lexical_family` | `positional_anchored`, through prism's **bms mode** (`*` and `.*` in column 1 only, no column-7 check, no inline split — #2505 built the mode for BMS, which *is* HLASM macro source; #2503 widened the gate to `lang_id in ("bms", "hlasm")` at both call sites). Trailing remarks are positional, not delimited, and stay in the code stream; operation-field anchoring is every rule's shield. |
| `invocation_model` | default (`by_name`), deliberately unlike bms/jcl: `L 15,=V(name)` + `BALR`, the `CALL` macro and `USING dsect,reg` reach extracted units by name, so the `unreferenced_by_name` census applies (#2866 corollary 4 answered *yes*). |
| Structural signature keys wired | 44 / 54 (10 explicit `None`, see §4) |
| Extraction-gauntlet tests | — (strict suite drives the real extractor directly) |
| Strict-signature tests (`test_hlasm_strict.py`) | 185 |

## 2. Identification surface — the `.asm` collision (#2503's core requirement)

`hlasm` claims `.asm` (contested — the x86/ARM `assembly` profile's oldest extension), `.mac`
(macro members) and `.hlasm` (IBM Z Open Editor / zAppBuild convention, uncontested). `.asm`
is registered in `_lens_config.py`'s `COLLISION_FREQUENCIES`, so Tier 1 never locks it on
extension alone (without that entry, `_calibrate_lookup_maps`' registration-order overwrite
would silently hand it to whichever profile registered last — the #2511 `.sql` lesson).
Routing then resolves in order:

1. **Tier 2 — `internal_discriminator`** (raw content, pre-comment-strip): tokens no x86/ARM
   assembler file can carry in operation-field position — `CSECT`, `DSECT`, `RSECT`,
   `AMODE`, `RMODE`, `USING`, and the CICS bridge pair `DFHEIENT`/`DFHEIRET`. `MEND` and `LTORG`
   no longer lock on their own (#7064): ARM `armasm` closes its `MACRO` with `MEND` too and has
   `LTORG`, so ten ARM64 `.asm` files in a .NET runtime checkout routed to hlasm. They count only
   with HLASM-only evidence: a `MACRO` whose prototype line carries an `&` symbolic parameter
   (armasm's are `$`), or an `AIF`/`AGO`/`ANOP`/`MNOTE` statement (`MEXIT`, `GBLA`, `SETA` exist
   in armasm and are not used). The name-field anchor (`^[A-Za-z0-9@#$]{0,63}[ \t]+`) refuses
   a `*` comment line, so a banner *mentioning* CSECT cannot lock a file. `assembly`
   deliberately has no internal_discriminator, so a z/OS fingerprint wins outright and a
   NASM/GAS file falls through.
2. **Tier 1.5 — ecosystem gravity**: discriminators `.mac`, `.jcl`, `.cbl`, `.cob`, `.cpy`,
   `.pli`, `.pl1`, `.bms` (the mainframe repo an HLASM member lives in). `.mac` is also in
   `extensions_needing_discriminator` (#7064): it is proof-only for hlasm, because NASM, MASM,
   troff and DSP macro files share it. A `.mac` locks hlasm only through the Tier 2 patterns
   above (an `&` macro prototype is enough, so maclib members route correctly). Disqualifiers
   `.nasm`, `.masm`, `.s`, `.S`, `.ld`, `CMakeLists.txt` collapse the hlasm claim in an
   x86/ARM neighborhood (the #377 toxic-neighbor mechanism, bms's `.map` shape).
3. **Extensionless PDS members (#7064)**: a file with no extension under a directory whose last dot-suffix is `asm`
   or `maclib` (`PAYR.ASM/ACCTPGM`, `SYS1.MACLIB/GETIT`; the dataset qualifier of an exported PDS) routes hlasm at
   Tier 1.5, but only with content evidence: the `internal_discriminator`, or hlasm winning the lexical scan.
   `library_directory_suffixes` on the definition holds the suffixes; `LanguageDetector._pds_library_lang` reads it.
   Pinned in `test_hlasm_strict.py`.
4. **Tier 3 — lexical scan** as the last resort, over both candidates' rules.

No shebangs (assembled by ASMA90), no exact filenames. `case_insensitive_imports: True`
(COPY members are PDS members).

## 3. What GitGalaxy detects

The x/y/z coverage #2503 asked for, plus the rest of the baseline schema. Identifier class
is `[A-Za-z@#$][A-Za-z0-9@#$]{0,62}` (ordinary symbols, 63 chars); every code-stream rule
anchors the operation field (`^name-or-nothing + blanks + OP`) and terminates it on
blank/EOL — never `\b`, which would fire between `WAIT` and `=` on a keyword operand
(`WAIT=YES` on a continuation line is the Rule 9 trap the strict suite pins).

### Call graph (`calls_out`, #7063)
- **`calls_out`** names the callee of three forms, one capture group: the `=V(name)` address constant (and its data form `DC [n]V[Ln](name)`, #7100);
  the `CALL name[,(parms)]` macro (the first operand is the target); and `LINK` / `XCTL` / `LOAD` / `ATTACH ... EP=name` (`LOAD`/`ATTACH` added 2026-10-30, #7064)
  (`EP=` may follow other keyword operands). `CALL (15)`, `CALL &SYM`, `EPLOC=`, `SF=` and
  `DFHPC TYPE=LINK` name no literal program and add no edge. The x86/ARM `assembly` profile is
  untouched. Strict suite: 33 new cases (152 -> 185) (one per form, plus the near-miss class and ReDoS payloads).
- **`LINK` / `XCTL EPLOC=field`** becomes an edge when the field is an in-file 8-byte name constant
  (`field DC CL8'NAME'`, or `DC C'NAME    '`), wherever the file defines it (a whole-segment pass,
  `_calls_out_file_pass`, since the literal shield blanks the constant for the per-unit scan). A field
  defined twice with different names, one defined outside the file (a `COPY` member, a run-time `MVC`), a
  name that is not a valid program name and `EPLOC=(reg)` add no edge. Strict suite: 44 new cases
  (185 -> 229) (#7063).
- **Macro uses** become call edges to the macro member (#7063, slice 3). A macro prototype (the line after
  `MACRO`) opens a unit named for the macro, so a `.mac` member or an in-file macro is a definition the call
  resolver indexes like a `CSECT`. Every operation-field name that is not a machine instruction, assembler directive
  or IBM system macro (`_NOT_USER_MACRO`) is named as a callee of its unit, with a `&LAB` / `LBL` name field allowed;
  the resolver keeps the names some unit defines and drops the rest, so an installation macro in another member
  becomes a file edge and a use of a macro defined in the same file does not. Cost: `calls_out_to` lists the
  unresolved operation-field names (installation or vendor macros whose member is not in the repository, and a
  system macro missing from the exclusion list); a line continued from a column-72 mark above is an operand, never a
  use (the zecs `EXEC CICS` option lines, found by `fact_crosscheck`). Strict suite: 52 new cases in `test_hlasm_macro_uses.py` (one `LINKX` near miss moved there).

### Topology (x)
- **`func_start`** — `name CSECT`, `name RSECT`, `name START` (and, #7063, a `MACRO` prototype's macro name): the named control sections
  other members reach via `=V(name)`/`CALL`. **Documented deviation from the issue text:**
  #2503 asked for DSECT here too, but a dummy section is a named storage *layout* that
  assembles no executable logic — #2856's type-declaration exclusion — so:
- **`class_start`** — `name DSECT` (the record/struct family, reached by `USING name,reg`).
  Named-class extraction is enabled via `_CLASS_START_NAMED_EXTRACTION_LANGS`.
- **`args`** — the MACRO prototype's symbolic-parameter list (`&LAB MYMAC &A,&K=dflt`),
  spanning the `MACRO` line onto the prototype line: the only construct that *declares*
  parameters (executable units receive theirs via the undeclared R1 convention — the #2773
  fallback family).
- Extraction runs through **Mode A** ("greedy to the next func_start match" — the
  bms/#3077 slot in `detector.py`'s routing tuple): control sections never nest, so each
  named section's body ends where the next section statement (or EOF) begins.
- **`branch`** — conditional branches only: extended mnemonics (`BE/BNE/BH/BNL/...` and `R`
  forms), `BC/BCR`, relative `J*`, branch-on-count/index loops (`BCT/BCTR/BCTG/BXH/BXLE`),
  compare-and-branch (`CIJ/CRJ/CLIJ/...`). Unconditional `B/BR/J/BAL/BALR/BAS/BASR` are
  `structural_boundaries`' (#2764: a call is not a decision), alongside the
  load/store/move/compare/arithmetic core and the assembler's structural directives.

### CICS / system bridges (y)
- **`ipc_rpc_bridges`** — `DFHEIENT`/`DFHEIRET` (the issue's named ask: the command-level
  entry/return bridge), z/OS `LINK`/`XCTL` with the `EP=/EPLOC=/DE=` operand shape, and the
  CICS program-control + container vocabulary shared verbatim with cobol/pli (#2990):
  `EXEC CICS LINK/XCTL/START/RETURN/RUN TRANSID/INVOKE`, `PUT/GET/MOVE CONTAINER`,
  `EXEC SQL`/`EXEC DLI`, and `CALL ASMTDLI/AIBTDLI/CEETDLI`.
- The whole CICS command surface is inherited from the cobol/pli vocabulary (#2990) so the
  three mainframe hosts count the same commands the same way: io (file/queue commands +
  native `OPEN/GET/PUT/READ/WRITE/CHECK/POINT` access-method macros), safety
  (`HANDLE CONDITION`, `ESTAE(X)/ESPIE/SPIE/SETRP` recovery installs), ui_framework
  (`SEND/CONVERSE` + the `DFHMSD/MDI/MDF` macros for mapsets kept in `.asm` members),
  concurrency (`ATTACH/DETACH/WAIT/POST` + CICS task coordination), and the rest.

### Macros (z)
- **`macros`** — `MACRO`/`MEND`/`MEXIT`, conditional assembly (`AIF/AGO/ANOP/ACTR/AREAD`),
  `MNOTE`, the `SET` statements and their `GBL*/LCL*` declarations; the name field widens to
  sequence symbols (`.SKIP ANOP`) and SET symbols (`&X SETA 1`) — bms's shape, verbatim.

### Notable single-owner / dual rulings (decision-table entries where they exist)
- `ABEND` → `high_risk_execution` **and** `panics_and_aborts` (the #2878 termination dual);
  `MODESET` → protection escape; `LOAD/DELETE EP=` → the loading-code family (pli's
  FETCH/RELEASE precedent).
- Storage RMW (`OI/NI/XI/OC/NC/XC/AP/SP/MP/DP`) → `state_mutation` (assembly.py's
  fallback-family ruling: a plain `ST`/`MVC` store is the language's baseline, not a
  re-assignment signal); register logicals + shifts (`NR/OR/XR/SLL/...`) → `bitwise_ops`.
  One owner per form.
- `FREEMAIN`/`STORAGE RELEASE` → `memory_alloc` **and** `cleanup` (pli's ALLOCATE/FREE
  dual); `CLOSE` → `cleanup` alone (#2841 C2).
- `name DC` (named, initialized storage) → `globals`; named `DS` is **excluded** by Rule
  17's enclosing-form ambiguity (the identical line is program storage in a CSECT and a
  zero-emission layout field in a DSECT). `GBLA/GBLB/GBLC` stay `macros`' (bms's ruling).
- `name EQU` + `RSECT` → `immutability_locks`; `EQU` was removed from the structural tally
  to keep one owner.
- `EX/EXRL` → `reflection_metaprogramming` (runtime instruction modification); `LA` is
  **excluded** from `pointers` (it is also assembler's everyday unsigned add — Rule 2);
  pointers = the `A`/`V` address constants (`DC A(x)`, `=V(sub)`).
- `WTO/WTOR` → `debug_prints` (operator dialog); `SNAP(X)/WTL` + CICS diagnostics →
  `telemetry`.
- `ESTAE 0` (handler **cancel**) → `safety_bypasses`, guarded out of `safety` by a
  negative lookahead the strict suite detonates (Rule 15).

## 4. Explicit `None` keys (10)

`closures` (every unit carries a name), `generics`, `comprehensions`, `test` + `test_skip`
(zUnit/Test4z execute COBOL/PL/I test cases, not assembler — the yacc ledger family),
`dependency_injection`, `inline_asm` (this *is* assembly — the assembly/agc ledger absence),
`encapsulation` (a non-section label is file-local by *lexical scope*, which #2766 rules out
— the perl `my`/shell `local` precedent), `regex_execution` (`TR`/`TRT` are table
translate/scan, no pattern — pli's INDEX/VERIFY exclusion), `hardcoded_secrets` (the
security lens's own detector covers hlasm).

## 5. Corpus / verification evidence

- **keyword-rosetta `data/hlasm/`** (companion PR, branch `corpus/hlasm2503`): 4-file
  COPY-chained shell, 13 CSECT units, 98 gate assertions, PASS. Notable engine facts it
  pinned: `api_orphan_credit` reads 0 because every uncalled CSECT's declaration line is
  itself an api hit (#2731, the go shell's shape); the string decoy works through the
  *unanchored* `EXEC CICS` alternations (statement-anchored rules cannot be struck
  mid-literal, so `DC C'EXEC CICS ABEND ...'` is the one shape that pins gitgalaxy#2535
  here).
- **Strict suite**: 185 cases — per-rule positive/negative coverage, schema completeness,
  collision routing through the real `LanguageDetector` (HLASM-in-`.asm` → hlasm, NASM-in-
  `.asm` → assembly), prism family checks (the #1898 C-name survival, third landing), Mode A
  extraction, and a 35-payload ReDoS detonation sweep including the issue's named "long
  macros" case. The adversarial pass caught and fixed two real defects pre-merge:
  `dead_code` firing on `* DC POWER SUPPLY NOTES` banner prose, and
  `_visibility_export_list` capturing a blanks-only region.
- **Golden crucible**: the corpus carries no z/Architecture sources; the assertion this
  change makes is *negative* — every NASM/bare-metal `.asm` file keeps `assembly` (see the
  engine PR's diff narrative).

## 6. Known gaps / follow-ups

- ~~No real-corpus HLASM in language-crucible~~ — crucible v1.5.0 added `hlasm/zecs` (the zECS
  CICS service's assembler) beside `che4z_hlasm` and `zopeneditor_sample` (22 files). *(2026-09-25)*
- Continuation semantics (non-blank column 72, resume at column 16) are still not modeled by the
  **signal** rules: a multi-line macro counts once per statement because the rules anchor on its
  first physical line. **`EXEC CICS` statements are the exception**: `core/hlasm_cics.py` (#3495)
  joins their continuations and parses the operands (§11).
- Extensionless PDS-style members (`HASH.ASM/MEMBER`, `*.MACLIB/MEMBER`) are not routed to hlasm
  (§12 sibling gap).
- `.mlc`/`.asmpgm` (other IBM DBB conventions) are unclaimed; add on demand.

## 11. CICS / mainframe system facts (added 2026-09-25)

The cross-language page is [cics_mainframe_facts.md](cics_mainframe_facts.md). What assembler gets:

- **Command-level `EXEC CICS`** (#3495). `core/hlasm_cics.py` rewrites each assembler statement, with
  its column-72 continuations joined, into the shape the COBOL walkers read. Assembler programs then
  get the same channels as COBOL:
  - call sites (LINK / XCTL / RETURN TRANSID);
  - CICS resource operations;
  - task control;
  - units of work, handlers and ABENDs.

  Operands resolve through `DC C'...'` constants. `OC v,v` and `CLC v,=F'n'` count as RESP checks.
  `name DFHEIENT` opens a program unit that other programs' LINKs resolve to.
- **Verification:** zECS's assembler programs are inside zECS's cross-verified counts: 61 CICS
  resource operations, 7 task-control rows and 134 unit-of-work rows, blind-reviewed in full.
- **Translation** (#5859, #4510, #11938, #11944; updated 2026-12-24). Command-level CICS assembler (`DFHEIENT` /
  `EXEC CICS`) and batch `CALL`able S/370 `CSECT`/`START` subprograms inside the subset in
  [hlasm_cics_design.md](hlasm_cics_design.md) are lowered to fixed-format COBOL (`det/hlasm.py` over the shared
  statement reader `core/hlasm_statements.py`), then det-ported and verified like COBOL. This covers core S/370
  binary arithmetic/multiply/divide/bitwise/shifts/loops, packed and zoned decimal (`PACK`/`UNPK`/`ZAP`/`AP`/`SP`/
  `CP`/`MP`/`DP`/`CVB`/`CVD`), variable-length moves/scans/byte-mask ops (`EX`/`TRT`/`MVCL`/`CLCL`/`ICM`/`CLM`),
  subprogram `CALL` (`CALL` macro and `=V(sub)` + `BALR`/`BASR 14,15`), aligned `DS nF`/`nH` arrays (`OCCURS`), `ORG`
  overlays (`REDEFINES`), and multi-DSECT `USING`/`DROP` rebinding. An independent POPS interpreter
  (`tests/tools/hlasm_interp.py`) and per-instruction differential (`tests/tools/hlasm_diff.py`, 341/341 snippets)
  cross-check the lowering against GnuCOBOL; committed cases cover CICS (`zecs-zecsnc`, `zecs-zecs002`,
  `zecs-zecsnc-generated`, `zecs-zecs002-generated`) and batch `CALL` (`carddemo-datfmt-hlasm`). Anything outside
  the subset — including EBCDIC/ASCII high-low collation, unnormalized `UNPK` into `C`, literal-pool over-reads (such
  as CardDemo `COBDATFT.asm`), and unsupported macros — is refused whole, by name.
- **IMS PSB / DBD macros** (`core/ims_gen.py`, #3477): cross-verified on CardDemo (39 facts,
  together with the JCL region steps).
- **Not supported:**
  - **macro-level CICS** (`DFHPC`, `DFHFC`, `DFHTC`, … — the pre-command-level API);
  - general macro expansion (a user macro that wraps `EXEC CICS` is not expanded);
  - any fact beyond CICS, DLI and IMS definitions outside the translation subset — for example, the
    register-level data flow of an assembler program the lowering refuses;
  - the body of a macro: a use is an edge, but a macro that wraps `EXEC CICS` or `CALL` is not expanded, so the
    callee in its body is attributed to the macro's own unit, not to each user;
  - an `EPLOC=` field whose name is not an in-file `DC CL8'...'`. The `CALL` macro, `LINK`/`XCTL EP=`, `EPLOC=`
    through an in-file constant and installation / in-file macro uses do become edges (§3, #7063).
- **Single-sourced:** HLASM CICS rests on one corpus (zECS, a small service). The burned-estate census
  (#6963) pins every burned assembler member: the two zECS programs lowered, CardDemo's two batch
  routines modelled by hand-written runtime code.

## 12. Real-file probe and `.asm`/`.mac` misrouting (2026-10-29, #7064)

**Misrouting.** The corpus DB (`master_db_v2.9.0`) labels 112 files `hlasm`; the ones from
non-mainframe repos were re-routed with the current engine:

| Source | DB files | Cause | Now |
|---|---|---|---|
| .NET runtime ARM64 `.asm` | 10 | `MEND` (armasm's macro closer) locked Tier 2 | `assembly` (fixed) |
| NASM `.mac`, MS-DOS `.MAC` | 18 + 5 | DB predates #4975 / `.mac` was uncontested | fixed for hlasm (proof-only `.mac`); NASM goes to easytrieve through its `%macro` discriminator (sibling gap) |
| illumos DSP `.mac`, FreeBSD troff `.mac` | 2 + 2 | same | no longer hlasm; DSP lands in plaintext, troff in easytrieve (sibling gaps) |

The 24 `.asm`/`.mac`/`.hlasm` files that matched the old discriminator were re-checked: the
real HLASM ones that lost only the `MEND` lock (`mac.asm`, `ASMWAIT.mac`) are recovered by the
`&`-prototype rule; the rest are `.hlasm` (Tier 1). Pinned in `test_hlasm_strict.py`.

**Probe.** Genuine z/OS assembler (about 18k lines of code stream, 94 files) was run through every rule:
che4z samples 35, IBM-Z-zOS 1, CardDemo 12, zopeneditor-sample 3, zECS 2 (all route hlasm), plus
42 members of two PDS-layout repos probed with the hlasm rules forced (they do not route, below). The emulator repo's 32 DB-labelled files were not probed here (see the addendum).

| Signal | Files / hits | Reading |
|---|---|---|
| `func_start`, `class_start`, `api` | 40 / 53, 22 / 46, 38 / 62 | CSECT/RSECT/DSECT fire as intended |
| `macros` | 30 / 427 | MACRO/MEND/MEXIT/AGO/MNOTE; correct |
| `args` | 6 / 11 | macro prototype line only |
| `branch` | 32 / 415 | `J`/`JZ`/`JE`/`BE` fire; includes IBM extended mnemonics. A trailing remark such as `@L1A` stays in the line (positional comment, expected) |
| `safety_bypasses`, `io`, `memory_alloc`, `concurrency`, `auth_middleware`, `cleanup` | fire | system macros (NOHANDLE, STORAGE OBTAIN/RELEASE, ENQ/DEQ, RACROUTE) match |
| `immutability_locks` | 45 / 771 | `R0 EQU 0` register equates: correct per the profile, but dominates the count |
| `dead_code` | 6 / 11 | commented-out instructions (`*TRY LR 1,1`): correct |
| `test`, `closures`, `generics`, `comprehensions`, `regex_execution`, `encapsulation`, `inline_asm`, `hardcoded_secrets`, `dependency_injection`, `system_config_mutation` | none | explicit `None`, nothing expected |
| `calls_out` | 0 | **defect at probe time**, since fixed by #7063 / #7068 (CALL macro and LINK/XCTL `EP=` callees now named; see §3) |

False positives and misses recorded:

- **`calls_out` read 0 on every real file at probe time** (the rule matched only `=V(name)`); #7063 / #7068
  merged while this probe was in flight and added the CALL macro and `LINK`/`XCTL` `EP=` forms. Not re-measured here.
- **`pointers`/`globals` over-count `DC V(name)`** (7 + 6 + 3 identical hits in one hash-table
  file): `DC V()` is an address constant, so it is a legitimate pointer, but it is also counted as
  a global; the same line owns two signals.
- **`api`/`func_start` double-count a CSECT line** (`DSNX@XAC CSECT` fires both): the documented
  dual ruling, not a defect.
- **`fragile_debt` matches `xxx` placeholders in message text** (`RETURN CODE xxx`, `DS CL3'xxx'`):
  15 hits in one file, none are debt.
- **`planned_debt` matches `LOAD EP=BPX1GLG` stub lines** (9 hits in one file) where "stub" is the
  system service name, not a TODO.
- **`reflection_metaprogramming` counts every `EX R5,TBL`** (execute-target); it is the
  instruction-level analogue, kept by design.
- **PDS members are not routed to hlasm.** Extensionless members under `*.ASM/` and `*.MACLIB/`
  directories go to `go` (19), `undeterminable` (19) and `plaintext` (4) in the two PDS-layout
  repos (Tier 2 never runs without a candidate extension). The member files are genuine z/OS
  assembler.

Defect classes (one item each, reported to churn; status as of 2026-11-05, #7100): (1) `BAL`/`BALR`/`BASR`/`ATTACH`/`LOAD` callee
forms: resolved. `LOAD`/`ATTACH EP=` is in `calls_out` (#7128), `BAL`/`BAS`/`BRAS`/`BRASL reg,NAME` names its target in
`calls_out_to` (#7773), `DC V(name)` too (#7783); `BALR`/`BASR`/`BASSM` stay indirect on purpose (register-only operands name
nothing), pinned in `test_hlasm_macro_uses.py` and `test_hlasm_strict.py` (`test_hlasm_calls_out_forms`);
(2) `fragile_debt`/`planned_debt` false positives on message text and stub names: resolved, both rules count a full-line
comment only (#7205), pinned by `test_hlasm_debt_ignores_operand_text`; (3) PDS-style
extensionless members unrouted; (4) non-hlasm `.mac` families still misroute (NASM and troff
into easytrieve, DSP into plaintext).

### Addendum (2026-10-30, #7064): emulator-repo probe, `calls_out` re-measure, PDS routing

**Emulator-repo probe.** A shallow, read-only clone of the S/370-family emulator repo (scratch copy, nothing committed) holds
128 `.asm`/`.mac`/`.hlasm` files (test programs for the instruction set). All 123 the scan kept route `hlasm` (160,865 lines,
122,610 of code); none went to `assembly`. Per signal: `func_start` 182 and `class_start` 70 (CSECT/DSECT/RSECT), `branch` 2,090,
`macros` 1,225, `api` 182, `pointers` 5,176, `planned_debt` 1, `fragile_debt` 121. `pointers` dominates because the tests are
`DC A()`/`V()` address tables (the same line also counts as a global, as in the earlier probe); `fragile_debt` is the `xxx`
placeholder class again (message text in expected-result tables), not debt. Nothing else new: no non-HLASM file was labelled
`hlasm`, so the DB's 32 emulator files are not a routing bug.

**`calls_out` after #7068: 0 of 182 functions, and that is correct for these files.** The tests contain no `CALL`, `LINK`,
`XCTL`, `ATTACH` or `LOAD` statement at all (0 each); control transfer is `BAL` 515, `BASR` 245, `BALR` 149, whose targets are
registers or in-file labels, so no external callee can be named. The same holds for the 8 `.asm` files in the held mainframe
corpora (0 CALL/LINK/XCTL/LOAD, 24 `BAL`, 1 `BALR`). The Che4z samples are not held in this checkout, so the CALL-macro and `EP=`
forms are covered by the strict suite (`test_hlasm_calls_out_forms`) but have no real-file count here. Defect class (1) narrows to
"`BAL` to an in-file label is an internal edge, not an import": now named in `calls_out_to` (#7773); the resolver drops names no unit defines.

**PDS routing.** Fixed (section 2, item 3). Members of the two PDS-layout repos are no longer split across `go`, `plaintext` and
`undeterminable` when they carry HLASM evidence. Sibling gaps (same mechanism, not done): `*.COPYLIB/`/`*.COBOL/` (cobol),
`*.PLI/` (pli), `*.JCL/`/`*.CNTL/` (jcl): each is one `library_directory_suffixes` entry plus a pin.

### Addendum (2026-10-30b, #7064): Che4z / IBM-Z-zOS `calls_out` re-measure, `.mac` misroute re-check

**Held on this box:** the Che4z LSP repo (35 `.asm`/`.mac`/`.hlasm` files), IBM-Z-zOS (1 file) and freebsd-src (5 `.mac`). Hyperion,
the MS-DOS tree and the NASM tree are **not held**: no number is given for them; their rows in section 12 stay as measured on the DB.

**Real-file `calls_out` (36 files scanned as a copy, 35 routed `hlasm`, 15 functions, 10 with a non-empty `calls_out_to`).**
Statement counts in the source: `CALL` 4, `LOAD` 3, `BAL` 3, `LINK`/`XCTL`/`ATTACH`/`BALR`/`BASR` 0. All 4 `CALL`s and 3 `LOAD`s are in
one file (`oeconsol.asm`). Reading:
- `CALL (15),...` takes the callee from a register, so there is no name to extract: correct to emit none.
- `LOAD EP=BPX1GLG` (and the read/write stubs) is **not** named: `calls_out` for that file is `BAKR`, `MODID`, `MGCRE` (system macros). `LOAD EP=` is the open form.
- The other 9 functions with callees name macro invocations (`MAC` -> `MAC_VIRTUAL`, `TEST` -> `TEST_1_BYTE`, ...), i.e. macro uses, not external programs.
- `BAL R14,GENMDB` (3) names in-file labels: an internal edge, not an import.

**Routing re-check.** The 5 freebsd-src `.mac` files (troff macro packages) route `easytrieve` (4) and `plaintext` (1); none is `hlasm`. Pinned
for uppercase `.MAC` and troff text in `test_uppercase_and_troff_mac_files_are_not_hlasm`.

**Defect classes for the consolidated issue (not filed here):**
1. `LOAD EP=name` is not named by `calls_out`; `BAL`/`BALR`/`BASR` to an in-file label is an internal edge, not modelled.
2. `fragile_debt`/`planned_debt` false positives on message text (`xxx`) and stub names; needs an hlasm override of the global debt rules and moves the golden master.
3. Non-hlasm `.mac` families land in `easytrieve` (NASM, troff) and `plaintext` (DSP).
4. PDS siblings `*.COPYLIB/`, `*.COBOL/`, `*.PLI/`, `*.JCL/`, `*.CNTL/` unrouted (one `library_directory_suffixes` entry plus a pin each).

No burned-estate program needs any of these.

### Addendum (2026-10-30c, #7064): `LOAD EP=` / `ATTACH EP=` named by `calls_out`

The Che4z probe found `LOAD EP=BPX1GLG` unnamed. `calls_out` now names the `EP=` callee of `LOAD` and `ATTACH` as it does for
`LINK`/`XCTL` (one alternative, same bounded keyword-run). Unchanged on purpose: `LOAD DE=`/`EPLOC=`/`(reg)`, `ATTACH EPLOC=`,
`DELETE EP=` (unloads, transfers nothing). Names no repo member defines (system modules such as `BPX1GLG`) are dropped by the
call resolver, so the gain is on installation modules. Pinned in `test_hlasm_calls_out_forms`.

**Sibling gaps (not done):** `LINKX`/`XCTLX`/`ATTACHX EP=` (extended forms; `LINKX` is pinned as a near miss since #7063, so
changing it is a decision); `BAL`/`BALR`/`BASR` to an in-file label (internal edge, unmodelled).
**Still open from the consolidated list:** `fragile_debt`/`planned_debt` false positives (moves the golden master); NASM/troff `.mac`
in `easytrieve` and DSP in `plaintext`; PDS siblings `*.COPYLIB/`, `*.COBOL/`, `*.PLI/`, `*.JCL/`, `*.CNTL/`.

### Addendum (2026-10-30d, #7064): PDS siblings `*.COBOL/`, `*.COPYLIB/`, `*.PLI/`

The PDS mechanism (section 2, item 3) now also names `cobol`, `copylib`, `cpy` (COBOL) and `pli`, `pl1` (PL/I) in
`library_directory_suffixes`. **The plan was wrong on one point:** the addendum above said each sibling was "one entry plus a pin".
That holds for hlasm and JCL, which have an `internal_discriminator`. COBOL and PL/I have none, and the all-language lexical scan labels
a real COBOL or PL/I member `go` (measured on a division-header program and a copybook), so an entry alone routes nothing. The lens
now carries a content shape per language (`_PDS_MEMBER_EVIDENCE` in `language_lens.py`): COBOL a division or section header, or a
level-numbered item with a `PIC`/`USAGE`/`OCCURS` clause (a copybook); PL/I the existing `_PLI_INCLUDE_BODY` (labelled `PROC`,
`DCL` with a level or attribute, `%INCLUDE name;`). A README or C text in the same directory, and a PL/I member in a `.COBOL/`
directory, are not claimed. Pinned in `test_pds_library_routing.py` (every suffix, upper and lower case, nested directories).

Measured, not counted over a real tree: the two held PDS-layout repos carry only `*.ASM/` and `*.MACLIB/` directories, so there
is no real COBOL/PL/I member count here. No burned-estate program needs this.

**Remaining slices:** JCL `jcl`/`cntl`/`proclib` (the JCL discriminator already proves the content; one key in `jcl.py` plus a pin,
left only for the 5-file limit); NASM/troff `.mac` in `easytrieve` and DSP in `plaintext`; `fragile_debt`/`planned_debt` (moves the golden).

### Addendum (2026-10-30e, #7064): NASM `.mac` no longer routes to easytrieve

Cause: easytrieve's `internal_discriminator` ends in a bare `%name` branch (Easytrieve macro call), which NASM's `%macro`,
`%endmacro`, `%define`, `%include`, `%if*`, `%rep` and `%1:` all match. The branch now refuses a digit and the NASM /
preprocessor directive words (word-bounded, so `%MACROX` and `%MSTFILE` still match). A NASM `.mac` now lands in `plaintext`
(no language owns it); pinned for each directive, upper and lower case, `.mac`/`.MAC` in `test_nasm_mac_files_route_to_no_mainframe_language`
and `test_easytrieve_internal_discriminator_strict`.

**Not done (sibling gaps):** the 4 FreeBSD troff `.mac` files that routed `easytrieve` at probe time are not held on this checkout, so
the line that matches is unconfirmed (a synthetic troff file already routes `plaintext`); DSP and MASM `.mac` stay `plaintext` on purpose
(no owning language). No burned-estate program needs any of these.

### Addendum (2026-10-30f, #7064): JCL library directories, `LINKX` / `XCTLX` / `ATTACHX` `EP=`

**PDS siblings for JCL.** `jcl` now lists `jcl`, `cntl`, `proclib` and `proc` in `library_directory_suffixes`, so an extensionless
member under `PAYR.JCL/`, `PAYR.CNTL/`, `SYS1.PROCLIB/` or `PAYR.PROC/` routes `jcl`. **The plan was wrong on one point:** no
`_PDS_MEMBER_EVIDENCE` entry was needed (measured: the all-language lexical scan already wins a job or PROC member on its `//` cards,
and `jcl` has no `internal_discriminator`, contrary to the cobol/pli addendum above). A README or C text in the same directory, and the
same job outside a library directory, stay unclaimed. Pinned in `test_pds_library_routing.py`. Not routed: IDCAMS / SYSIN control cards
in a `.CNTL/` member (no `//` cards; no owner).

**Extended forms.** `calls_out`, `ipc_rpc_bridges` and the `LINK`/`XCTL EPLOC=field` pass now take `LINKX`, `XCTLX` (and `ATTACHX` for
`calls_out`) beside the base macros; `LINKX` / `XCTLX` join the mnemonic list. The `LINKX EP=` near miss pinned by #7063 flips to a
named callee. Still near misses: `LOADX`, `CALLX`, `DELETEX`, `LINKXX`, `LINKX EPLOC=(reg)` / `DE=`. Pinned in
`test_hlasm_calls_out_forms`, the `ipc_rpc_bridges` rows and `test_eploc_names_the_constant_eploc_program`.

**Not done (sibling gaps):** `BAL`/`BALR`/`BASR` to an in-file label (internal edge); `fragile_debt`/`planned_debt` false positives
(moves the golden master); troff / DSP / MASM `.mac`. No burned-estate program needs any of these.

### Addendum (2026-10-30g, #7064): troff `.mac` no longer routes to easytrieve

The 5 FreeBSD troff `.mac` files are held on the box (`share/doc/{usd,psd}` and `usr.bin/fortune/tools`). Re-routed with the engine: 4 landed
`easytrieve` ("Collision Resolved") and 1 `plaintext`. **The earlier guess was wrong:** no easytrieve discriminator line matches them. Cause:
hlasm needs proof for `.mac` (`extensions_needing_discriminator`), easytrieve did not, so it was the only unproven claimant and won the Tier-3
lexical fallback for any `.mac` nobody proved. Easytrieve now lists `.mac` in `extensions_needing_discriminator` too: all 5 files route off
easytrieve and hlasm. Real Easytrieve `.mac` (FILE / JOB / PRINT / REPORT / PROC / MACRO / `%name` / `END-*`) still routes easytrieve in every
neighbourhood; `.ezt` / `.ezp` are unchanged. Pinned in `test_easytrieve_macro_language_collision.py`.

With NASM (section 12 addendum e), ARM64, MS-DOS `.MAC` and troff all out of hlasm and easytrieve, every non-mainframe family from the DB's 112
`hlasm`-labelled files is re-routed. **Sibling gaps (not done):** DSP and MASM `.mac` stay non-mainframe with no owning language. No burned-estate
program needs any of these.

### Addendum (2026-10-30h, #7064): `fragile_debt` / `planned_debt` count full-line comments only

**Cause.** The detector runs the two debt rules over the code stream as well as the comment stream, and `hlasm` bound the shared
global patterns. Operand text therefore counted: `DC CL3'xxx'`, a trailing remark `MESSAGE xxx`, and `LOAD EP=BPX1GLG  STUB LOADER`
(a system service called STUB). Measured on a 5-line file before the change: `planned_debt` 1, `fragile_debt` 4; only the one `* HACK`
line is debt.

**Fix.** `hlasm` now wraps the same shared patterns (so the multilingual marker lists are unchanged) behind a line anchor: a marker
counts only on a line that starts `*` or `.*` (a full-line comment or macro comment). Trailing remarks and operands no longer count, and
the count is one per comment line rather than one per marker. Pinned in `test_hlasm_strict.py` (`test_hlasm_debt_*`: comment forms in
upper/lower case, operand/remark/stub text, marker on the next statement, indented `*`).

**Re-measure on the held emulator tree** (123 `.asm` files, the repo that gave 121 `fragile_debt` hits of the `xxx` class): the `xxx`
hits are gone; what remains is prose in `*` comments that really says "bug" (`CLCL.asm` and the `CLCLE-0n` files, 4 each, all on comment
lines) and 1 `planned_debt` in `CDSG.asm`. A real `TODO` in a trailing remark after an instruction no longer counts (accepted: the
remark is positional text, not a comment line).

**Probe status.** Every signal row of section 12 now has a measured reading on genuine z/OS assembler, and the defect classes are:
misrouting (fixed, addenda b-g), `calls_out` forms (fixed, c/f), PDS routing (fixed, d/f), debt false positives (fixed, here). Left:
`BAL`/`BALR`/`BASR` to an in-file label is an internal edge, not modelled (a design decision, unmeasured); DSP / MASM `.mac` have no
owning language; the Hyperion-class, MS-DOS and NASM trees are not held, so those rows stay as measured on the corpus DB. Other assembler
profiles (`assembly`, `agc_assembly`) bind the same global debt rules and may overcount operand text the same way (not measured).
No burned-estate program needs any of these.

### Addendum (2026-10-30i, #7064): `assembly` / `agc_assembly` debt sibling measured; probe item closed

**Measured** on the language-crucible assembly corpus (227 `assembly` files, 10 `agc_assembly`; a scratch scan, nothing committed).
`agc_assembly` reads 0 / 0 (`planned_debt` / `fragile_debt`): nothing to fix. `assembly` read 102 / 7. The comment-line hits are
legitimate (`; TODO`, `/* XXX ... */`, prose "stub" in a `//` block). The false positive is a directive: one file (`ape.S`) defines a `.stub`
macro and uses it about 47 times, each counted as planned debt. Unlike hlasm, a line anchor is wrong here: a trailing `; TODO` after an
instruction is a real comment in this dialect family, so the fix is narrower, a marker preceded by `.` (a directive name) does not count.

**After:** `assembly` 55 / 7, `ape.S` 52 -> 5. Pinned in `test_assembly_strict.py` (comment forms in `;`, `#`, `//`, `/* */`, `@`; directive
names `.stub`, `.todo`, `.hack`, `.xxx`, `.fixme`, `.wip`). Left as accepted: the label `stub:` and operand symbol `stub,globl` (2 lines in
`ape.S`) still count; there is no line-position-free way to tell them from `STUB:` in a comment.

**Probe status (closing).** All signal rows of section 12 have measured readings on genuine z/OS assembler; each defect class found is fixed
(addenda b-i) or recorded: `BAL`/`BALR`/`BASR` to an in-file label is an internal edge, not modelled (a design decision); DSP / MASM `.mac`
have no owning language. The Hyperion, MS-DOS and NASM trees are not held, so those rows stay as measured on the corpus DB. No burned-estate
program needs any of these.

### Addendum (2026-10-31, #7064): consolidated post-fix probe, per signal

Read-only measurement with the engine at HEAD after the fixes above. **Held and probed (copied to scratch, 44 files, 2,638 lines):** Che4z
LSP samples (35 `.hlasm`/`.asm`), IBM-Z-zOS `oeconsol.asm` (939 lines, the only large file), zECS (2), zopeneditor-sample (2), CardDemo (2 `.asm`
and 1 `.mac`). The scan routed 43 files `hlasm`; the one kept out is a 58-line Che4z `basics.hlasm` under the zero-density threshold
(`Signals: 0`). **Not held, so not re-measured here:** Hyperion (scan outputs only, no source), the emulator tree, the two PDS-layout repos, MS-DOS
and NASM; their rows in section 12 and its addenda stand as measured then. The corpus is small and mostly Che4z test fixtures, so counts are
shape checks, not rates.

Per signal, from the profile's rules run over the raw files (files / hits), with the reading on what fires:

| Signal | Files / hits | Reading |
|---|---|---|
| `func_start` / `class_start` | 21 / 21, 4 / 6 | 15 `MACRO` (a macro is a unit), 3 `DFHEIENT`, 1 `CSECT`, 2 more; `DSECT` as class. Correct |
| `args` | 4 / 4 | Only macros with an operand prototype; 11 of the 15 macros take none. Correct |
| `macros` | 20 / 68 | `MACRO`/`MEND`/`AIF`/`MNOTE`. Correct |
| `calls_out` | engine: 11 of 21 functions non-empty | `LOAD EP=` x3 in `oeconsol` named (`BPX1GLG`, `BPX1RED`, `BPX1WRT`); macro uses named (`MVSWAIT` -> `ASMWAIT`, `TEST` -> `TEST_1_BYTE`...). `CALL (15),...` x4 names nothing: correct (register target). `BAL` (10 lines, in-file labels) not an import |
| `branch` | 5 / 89 | `BC`, `BZ`, `BE`, `BNE`: correct |
| `high_risk_execution` | 3 / 22 | `MODESET` 11, `LOAD EP=` 3, `DELETE EP=` 3, `EXEC CICS ABEND` 2. `DELETE EP=` unloads rather than executes; it is kept on purpose (rule comment, #2878) |
| `safety_bypasses`, `io`, `memory_alloc`, `concurrency`, `ui_framework`, `cleanup`, `telemetry`, `time_date_logic`, `ipc_rpc_bridges`, `listeners` | fire | `NOHANDLE` 19, `STORAGE OBTAIN/RELEASE`, `WAIT`/`POST`, CICS `SEND`/`RECEIVE`/`WRITEQ TD`/`ASKTIME`: correct |
| `pointers` | 1 / 12 | `=A(`/`=AL4(` literals in `oeconsol`; correct |
| `globals` | 5 / 53 | `DC` data definitions; a `DC A()` or `DC V()` line can also match `pointers`, the dual ownership recorded in section 12 |
| `immutability_locks` | 9 / 109 | `EQU`: 80 of 110 `EQU` lines are plain numeric (register) equates, so the signal is dominated by register names, not constants |
| `reflection_metaprogramming` | 1 / 3 | `EX R,...` execute target (instruction-level analogue), by design |
| `dead_code` | 4 / 8 | `*TRY LR 1,1` instruction-shaped comments in `comments.hlasm`; correct |
| `planned_debt`, `fragile_debt` | 0 / 0 | no marker on a comment line in these files; the `xxx` / `STUB` operand false positives of section 12 are gone |
| `bitwise_ops`, `debug_prints`, `explicit_casts`, `thread_sleeps`, `panics_and_aborts`, `decorators`, `import`, `ownership`, `doc` | fire | `SLL`/`NR`, `WTO`, `UNPK`, `STIMER WAIT`, `ABEND`, `AMODE`/`RMODE`, `COPY`, `AUTHOR:`, `Function:` |
| `safety`, `scientific`, `spec_exposure`, `ssr_boundaries`, `events`, `sync_locks`, `auth_middleware`, `serialization_parsing` | 0 | nothing in these files uses the construct (the CICS ones need `EXEC CICS WEB`/`SIGNAL`/`TRANSFORM`, absent here) |
| `test`, `closures`, `generics`, `comprehensions`, `regex_execution`, `encapsulation`, `inline_asm`, `hardcoded_secrets`, `dependency_injection`, `system_config_mutation` | `None` | explicit, nothing expected |

**No new false positive and no new miss found** on this set. The recorded false-positive classes of section 12 are each either fixed (routing,
`calls_out` forms, debt) or a documented design choice (`api`/`func_start` on a `CSECT`, `pointers`/`globals` on `DC V()`, `EX`).

**Sibling gaps (not filed, for churn):**
1. `immutability_locks` is dominated by register `EQU` (73% of `EQU` lines here); a rule that counts only non-register equates would change the golden master.
2. `BAL`/`BALR`/`BASR` to an in-file label is an internal edge that nothing models (unmeasured beyond 10 lines).
3. `DELETE EP=` counts as `high_risk_execution` (unload, not a transfer): intended by #2878, but unreviewed against real use.
4. A coverage gap, not a defect: Hyperion-class source, the emulator tree and the PDS repos need to be held again for a rate-level re-measure.
5. DSP and MASM `.mac` still have no owning language; `assembly`/`agc_assembly` debt rules (fixed for `assembly` in #7218).

No burned-estate proof claim is made; the CardDemo files are measured as scanner input only.

### Addendum (2026-11-05, #7100): `LOAD` / `ATTACH[X] EPLOC=field` through an in-file constant

The `EPLOC=field` pass (#7063) now also covers `LOAD`, `ATTACH` and `ATTACHX`, resolving the field through the same in-file
`DC CL8'name'` rule (ambiguous or absent constants, `EPLOC=(reg)` and `DE=` add no edge). This supersedes "Unchanged on purpose:
`LOAD EPLOC=`, `ATTACH EPLOC=`" above. Pinned in `test_eploc_names_the_constant_for_load_and_attach` and
`test_load_attach_eploc_negatives`. Still open: `BALR`/`BASR` (register-only, no dataflow).
