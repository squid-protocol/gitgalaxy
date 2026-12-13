---
description: "Snapshot 2026-12-02 against `main`: what GitGalaxy reads in Apollo Guidance Computer source, and how blind LLM reviews measured it."
---
# AGC Assembly — Structural Signature Coverage

Snapshot updated 2026-12-02 against `main` (`cea6c14264`), after the Apollo 11 LLM review (epic
[#9972](https://github.com/squid-protocol/gitgalaxy/issues/9972), PR
[#9977](https://github.com/squid-protocol/gitgalaxy/pull/9977)). It replaces the 2026-08-20 snapshot. Sources:
`gitgalaxy/standards/language_standards/languages/agc_assembly.py` (the rules),
`gitgalaxy/standards/language_standards/agc_syntax.py` (labels, opcodes, calls and routine ends),
`tests/extraction/languages/test_agc_*.py`, `tests/llm_read_baseline_agc_assembly.json` (the review's grades) and
GitHub issues. Re-check the numbers before trusting them if this page looks old.

**How AGC is measured.** No parser, compiler or analyser can check an AGC call graph: AGC has no tree-sitter grammar,
the yaYUL assembler emits no call graph, and Universal Ctags only lists labels. So the evidence is **blind LLM
reviews** (§10): Claude and Gemini readers each read Apollo 11 files against a written contract, without seeing each
other or the engine, and the engine was graded against their answer keys. **The reviewers are LLMs, not people. No
AGC programmer has signed any field.** The [language sheet](../language_sheets/notes/agc_assembly.toml) shows the
same numbers under method `llm-read`.

## 1. At a glance

| Field | Value |
|---|---|
| `_meta.status` | `production` |
| `_meta.target_version` | Apollo Guidance Computer (Luminary 099 / Comanche 055 — Apollo 11) |
| `lexical_family` | `line_exclusive` (`#` line comments; the language has no string literals) |
| Structural signature keys wired | 37 / 48 (11 explicit `None`, see §4) |
| Routines (functions) vs blind LLM readers | 99.9% recall (3,792 of 3,797 entries), 95.4% precision (of 3,974 reported) |
| Call sites vs blind LLM readers | 11,671 of 11,672 (the one miss is a grading-script misattribution) |
| Jumps (`TCF`, `GOTO`, branches) vs blind LLM readers | 8,156 of 8,174 (the rest are runtime-indexed `INDJUMP` words) |
| Dedicated test cases | 311 (`test_agc_assembly.py` 151, `test_agc_assembly_strict.py` 100, `test_agc_apollo_read1_9972.py` 60) |

## 2. Identification surface

- **Extensions:** `.agc`.
- **Exact filenames / shebangs:** none (AGC code is hardware- or emulator-resident).
- **Discriminators:** `.agc`, `yaYUL` (the Virtual AGC assembler).
- **Gate 5.1:** AGC listings open with a long comment header, so the monotony gate no longer judges them on it
  ([#9963](https://github.com/squid-protocol/gitgalaxy/issues/9963)); before, Luminary's Pinball and both erasable
  maps were dropped from scans.

## 3. What GitGalaxy reads

### Routines, calls and jumps (the call graph)

AGC code runs in two languages. **Basic** code is the machine's own instructions, one per line (`TC NOVAC`).
**Interpretive** code (entered by `TC INTPRET`, left by `EXIT`) is a virtual machine for vector arithmetic: a line holds
one or two operations and their operands follow on later lines, in order. `agc_syntax.py` knows both instruction sets
(the interpretive table is checked against the interpreter's own dispatch tables) and the assembler's label syntax
(`+ - / . * = ? ' , ( ) &` are label characters; a column-1 signed number is a location offset, not a label).

- **Routine (the #9971 contract, owner rulings 2026-12-02).** A label is a routine when, inside its own program
  directory, something calls it, names it in an address constant (`CADR`, `2CADR`, `ADRES`, `GENADR`, `REMADR` ...),
  jumps to it from another file, lists it in a jump table entered by an indexed jump, or declares it in a formal
  `PROGRAM NAME` header. A label that is only jumped to from its own file is a local label inside the routine above
  it. Code no routine owns (the interrupt vectors, for example) becomes a synthetic unit named `<FILESTEM>`.
- **Routine end.** `TC Q`, `RETURN`, `RVQ`, `TC L`/`TC A` and returns through a saved address end a routine; `EXIT`
  only leaves interpretive mode. Trailing constant tables and bank directives are not part of the routine.
- **Calls** (`calls_out_to`): `TC`/`TCR`; interpretive `CALL`/`STCALL`/`RTB`/`CALRB` (target on the next operand
  line); the real target named after a dispatch helper (`TC BANKCALL` / `CADR X`, `TC POSTJUMP`, `TC WAITLIST` /
  `2CADR X`, `TC NOVAC`/`FINDVAC` / `2CADR X`, `TC USPRCADR` / `CADR X` ...); `DCA X` / `DXCH Z` through a 2CADR constant
  (also `TC/TCF SUPDXCHZ` across superbanks). Register returns (`TC Q`) are not calls.
- **Jumps** (`transfers_to`): `TCF`, `BZF`, `BZMF` and interpretive branch operands (`GOTO`, `BPL`, `BZE`, `BMN`,
  `BHIZ`, `BOV`, `BON`/`BOFF` targets ...).
- **Namespaces:** each program directory (`Comanche055/`, `Luminary099/`) resolves on its own
  ([#9964](https://github.com/squid-protocol/gitgalaxy/issues/9964)); a Luminary call never lands in Comanche.

### Signal keys

Grouped by the phase headers in `agc_assembly.py`; what each regex actually matches for AGC.

**Phase 1: Logic topology & structure**
| Key | What it captures for agc_assembly |
|---|---|
| `branch` | Conditional opcodes only: `BZF BZMF BZE BMN BPL BMI CCS OVSK BVBZ` (unconditional `TC`/`TCF` are not decisions, #2764). |
| `args` | Hardware registers (`A Q L Z`) after a real math/memory opcode, plus `EBANK=`/`FBANK=`/`BBANK=` declarations. |
| `structural_boundaries` | Instruction-flow and data-marker opcodes: `CA CAF CS TS DXCH ... TC TCF TCR CALL GOTO RESUME RETURN`, `SETLOC BANK COUNT ADRES OCTAL DEC 2DEC BLOCK ERASE`. |
| `func_start` | A column-1 label on any basic or interpretive instruction (`agc_syntax.func_start_pattern()`), kept only when the #9971 contract makes it a routine (scope filter `agc_program_entry`). |

**Phase 2: Risk & structural integrity**
| Key | What it captures for agc_assembly |
|---|---|
| `safety` | `INHINT RELINT TC DOWNRUPT CS ERESTORE MUST RESTORE EDRUPT`. |
| `safety_bypasses` | `TC JOBSLEEP TC JOBWAKE TCF 2 TASKOVER TCF ADRERR`. |
| `high_risk_execution` | `CURTAINS SOFTWARE RESTART SYSTEM_FAILURE WHIMPER HALT`. |
| `io` | `DSKY CHANNEL READ WRITE`, `V\d+N\d+`, `OUT\d+`/`IN\d+`. |
| `api` | A column-1 label `EQUALS` declaration. |
| `state_mutation` | `TS DXCH LXCH QXCH XCH INCR AUG DIM WRSUB AUGMENT DIMINISH STORE STQ STCALL DAS`. |
| `dead_code` | A commented-out opcode line: `#` then `TCF CCS INDEX BZF BZN CA CS`. |
| `doc` | Header comments: `# Page`, `MOD BY`/`MOD NO`, `FUNCTIONAL DESCRIPTION`, `SUBROUTINE`, `PURPOSE`, `CALLING SEQUENCE`, `PROGRAM`, `REVISION`. |
| `test` | `TC ALARM2 SELFCHECK ROPECHK ERASCHK CNTRCHK CHECK TC BANKJUMP`. |

**Phase 3: Architecture & domain sensors**
| Key | What it captures for agc_assembly |
|---|---|
| `concurrency` | `PRIO1`-`PRIO9`, `EXEC`, `TC NOVAC`, `TC WAITLIST`, `TC FINDVAC`, `ENDOFJOB`, `PHASCHNG`, `AWAKE`, `SLEEP`, `VARDELAY`. |
| `ui_framework` | DSKY vocabulary: `V \d+`, `N \d+`, `NOUN`, `VERB`, `ENTER`, `PROCEED`. |
| `globals` | `FLAGWRD\d+` and a label `ERASE` (an erasable-memory allocation). |
| `scientific` | Interpretive vector/orbital math: `VAD VSUB BDSU DDV DMP DSU SQRT ... DOT CROSS UNIT ABVAL VXV VXM MXV`. |
| `reflection_metaprogramming` | `INDEX`, `TC INTPRET`, `DXCH 0000`, `RVQ`. |
| `import` / `_dependency_capture` | `BANK` and `SETLOC` lines and their target. |
| `ownership` | `# MOD BY:` and author/maintainer header lines. |

**Phase 4: Specialized subsystems**
| Key | What it captures for agc_assembly |
|---|---|
| `planned_debt` / `fragile_debt` | The shared TODO/FIXME-family markers. |
| `spec_exposure` | `GSOP LUMINARY COMANCHE COLOSSUS SUNDISK SUNBURST`, `PCR \d+`, `PCN \d+`, `SPEC-\d+`, `# REF:`. |
| `events` | Interrupts: `RUPT TIME1 TIME2 KEYRUPT UPRUPT DOWNRUPT RADAR OPTIC HANDRUPT ERRUPT`. |
| `macros` | `MACRO`, `ENDMAC`, `DEFINE`. |
| `pointers` | `INDEX INDIRECT POINTER CADR FCADR ECADR` and a leading `*` address sigil. |
| `memory_alloc` | `ERASABLE FIXED EQUALS SHARE`. |

**Phase 5: Resource management & stability**
| Key | What it captures for agc_assembly |
|---|---|
| `telemetry` | `DNTM DOWNLINK TELEM TM DUMPTEL`. |
| `debug_prints` | `FLASH PINBALL OUT\d+`. |
| `panics_and_aborts` | `POODOO BAILOUT TC ALARM ABORT`. |
| `thread_sleeps` | `TC JOBSLEEP`, `VARDELAY`. |
| `bitwise_ops` | `MASK AD SU MULT DV`. |
| `sync_locks` | `INHINT RELINT LOCK UNLOCK`. |
| `immutability_locks` | `FIXED MEMORY`. |
| `cleanup` | `ENDOFJOB RESUME` (`EXIT` is a mode change, not teardown). |
| `listeners` | `EVENT WAIT`, `TC WAITLIST`. |

## 4. What GitGalaxy explicitly does not track

Eleven keys are `None`: `class_start` (no objects), `closures`, `decorators`, `generics`, `comprehensions`,
`ssr_boundaries`, `dependency_injection`, `inline_asm` (AGC source *is* the assembly), `test_skip`,
`explicit_casts` (`EXTEND` is an opcode-mode prefix, not a cast, #2898) and `encapsulation` (no visibility construct;
the old pattern matched every label, #2766).

## 5. Known limitations (accepted, not fixed)

- **Comment-only entries are not routines.** A label whose only sign of being an entry is a comment ("IMU CAGE OFF
  ENTRY") stays a local label under the #9971 contract. These are most of the routines readers listed that the engine
  does not have (215 in §10).
- **Runtime-indexed jumps are not followed.** `INDEX X` then `TC TABLE` lands on `TABLE+n` at run time (`INDJUMP`
  words, `TC REPLACER` with an index register); the engine records the table, not the word it lands on.
- **A return point stored by `SSP`** (the next label below the store) is a local label, not an entry. The accepted
  cost is Comanche's `PREDICT3`, which really is dispatched later by `GOTO`.
- **No data-reference model.** Reads and writes of erasable cells are not edges; only calls and jumps are.
- **`fcall_data.src_func_name` is empty** for real functions (by design in `record_keeper.py`).

## 6. Test depth

- `tests/extraction/languages/test_agc_assembly.py` (151): extraction gauntlet for `func_start`, `args` and
  `_dependency_capture` (epic #813, #857).
- `tests/extraction/languages/test_agc_assembly_strict.py` (100): strict signature cases per key (epic #518, #572,
  #1074).
- `tests/extraction/languages/test_agc_apollo_read1_9972.py` (60): one section per read-1 defect (#9963-#9971) and per
  owner ruling, taken from real Apollo 11 lines.
- `tests/tools/test_language_sheets.py`: the `llm-read` baseline reaches the sheet.

## 7. Relevant closed work

**The Apollo 11 LLM review (2026-12-02, epic [#9972](https://github.com/squid-protocol/gitgalaxy/issues/9972)).**
Read 1 (four Claude readers, 20 files) found nine defects; all were fixed in PR
[#9977](https://github.com/squid-protocol/gitgalaxy/pull/9977):
[#9963](https://github.com/squid-protocol/gitgalaxy/issues/9963) Gate 5.1 dropped real files on their comment header ·
[#9964](https://github.com/squid-protocol/gitgalaxy/issues/9964) both programs resolved as one namespace ·
[#9965](https://github.com/squid-protocol/gitgalaxy/issues/9965) label grammar ·
[#9966](https://github.com/squid-protocol/gitgalaxy/issues/9966) routine rule blind to interpretive entries ·
[#9967](https://github.com/squid-protocol/gitgalaxy/issues/9967) routine ends ·
[#9968](https://github.com/squid-protocol/gitgalaxy/issues/9968) `TC` call capture ·
[#9969](https://github.com/squid-protocol/gitgalaxy/issues/9969) interpretive calls never recorded ·
[#9970](https://github.com/squid-protocol/gitgalaxy/issues/9970) calls through address constants ·
[#9971](https://github.com/squid-protocol/gitgalaxy/issues/9971) the routine contract (owner rulings) and jumps.
Before it, the published teardown's numbers were inflated: half of Pinball's "16 linking files" were Luminary files
resolved into Comanche.

**Earlier hardening:** [#572](https://github.com/squid-protocol/gitgalaxy/issues/572) → PR
[#743](https://github.com/squid-protocol/gitgalaxy/pull/743) (strict tests; `func_start` could cross a newline) ·
[#857](https://github.com/squid-protocol/gitgalaxy/issues/857) → PR
[#931](https://github.com/squid-protocol/gitgalaxy/pull/931) (extraction tests; missing `CAF` and 24 other opcodes) ·
[#1054](https://github.com/squid-protocol/gitgalaxy/issues/1054) → PR
[#1063](https://github.com/squid-protocol/gitgalaxy/pull/1063) (a 250-function cap froze Pinball's count) ·
[#1949](https://github.com/squid-protocol/gitgalaxy/issues/1949) (`RELINT`/`EXIT` ended routines early; one-line
routines dropped) · [#2764](https://github.com/squid-protocol/gitgalaxy/issues/2764) (`branch` counted unconditional
transfers) · [#2766](https://github.com/squid-protocol/gitgalaxy/issues/2766),
[#2898](https://github.com/squid-protocol/gitgalaxy/issues/2898) (contract-level `None` keys).

## 8. Real-world evidence

The only public AGC estate of size is [`chrislgarry/Apollo-11`](https://github.com/chrislgarry/Apollo-11): Comanche055
(Command Module) and Luminary099 (Lunar Module), 175 `.agc` files. The §10 review scanned all of it at `247dd7d`.
`language-crucible/data/agc_assembly/apollo-11/` keeps 10 of those files for `crucible_check.py`.

## 9. Before the review: the 2026-08-20 ctags comparison

ctags' generic `Asm` parser tags every column-1 label, so it could only check label *existence*. That comparison
(ledger entries in `docs/self_scan/tri_comparison_ledger.json`) found GitGalaxy right on 35 labels ctags cannot tag
(`TIG-35`, `-1CHK`) and led to #1949. It says nothing about which labels are routines or what they call; §10 does.

## 10. Blind LLM review of Apollo 11 (2026-12-02)

**Method.** The two-read method used for COBOL and JCL. A written brief (the #9971 contract, the language in brief, an
output schema) went to readers who saw only the Apollo 11 source: no scan, no engine code, no other reader's key. Each
reader listed, per file, every routine entry (with the rule that makes it one), local label, call site and jump. The
engine's scan of the whole repository was then graded against every key, and every disagreement was ruled from the
source; defects went to #9963-#9971 and were fixed before the grades below.

| Readers | Keys | Files read |
|---|---|---|
| Claude subagents (read 1, then whole-repository batches) | 32 | 159 |
| Gemini 4 Neon, high effort (three rounds, the last on 2026-12-02 evening) | 20 | 43 |

Together the readers covered 173 of the 175 files; 29 files were read by both models.

**Grades** (engine `cea6c14264`, `tests/llm_read_baseline_agc_assembly.json`):

| | Claude keys | Gemini keys | All |
|---|---|---|---|
| Routines matched (recall) | 1,963 of 1,966 | 1,829 of 1,831 | 3,792 of 3,797 (99.9%) |
| Routines reported in the files read | 2,093 | 1,881 | 3,974 (precision 95.4%) |
| Call sites matched | 6,005 of 6,006 | 5,666 of 5,666 | 11,671 of 11,672 |
| Jump sites matched | 4,792 of 4,798 | 3,364 of 3,376 | 8,156 of 8,174 |

- **Routines** are counted inside the contract: the 215 entries readers promoted only on a comment are
  out of scope (§5). "Reported" is every routine the engine has in the files read; the extra ones are mostly labels the
  contract makes routines that readers listed as local (jump-table targets such as the interpreter's opcode handlers,
  labels jumped to from another file). They were not each re-ruled.
- **Calls and jumps** are graded site by site: a key's call site agrees when the engine's routine owning that line
  lists the target. This measures recall of the readers' sites, not precision.
- **What is left:** every remaining disagreement is a known case. Jumps: 18 runtime-indexed `INDJUMP` words. Routines: `REPLACEP`/`REPLACEY` (reached by an indexed `TC REPLACER`, found by both models) and `PREDICT3` (the accepted SSP cost). Calls: `V82CALL`, a line the grading script gives to the wrong routine. Two arguable edges stay as they are: `SIZETAB` (a table of `TC` words read as address constants) and Luminary's `SUPERJOB` (named by `GENADR SUPERJOB +1`, so a routine under the contract, though the word itself is only loaded into BRUPT and run by `RESUME`). Routine end lines agree exactly for 3,419 of 3,792 matched routines; most of the rest differ on whether trailing words belong to the routine.

**What this does not prove.** The readers are LLMs; agreement between two models and the engine is evidence, not a
signature. One historical code base is the whole corpus, and the contract itself is an owner ruling, not an AGC
standard.
