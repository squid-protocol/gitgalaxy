---
description: "*2026-10-03. A fourth public COBOL/CICS estate, from a different IBM team than CBSA and GenApp, onboarded to test how"
---
# Estate 4: IBM DBB MortgageApplication

> **Dated historical snapshot (2026-10-03).** This is the onboarding record of the estate. The numbers below were measured once and are not updated. For current counts (translated whole, level per program, per estate) read the generated
> [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md)
> (#5280, #5282).

*2026-10-03. A fourth public COBOL/CICS estate, from a different IBM team than CBSA and GenApp, onboarded to test how
far the deterministic translator and the equivalence harness generalise.*

## Why this estate

| candidate | licence | COBOL | verdict |
|---|---|---|---|
| **IBM DBB MortgageApplication** (`IBM/dbb`, `zBuilder/MortgageApplication`) | Apache-2.0 | 6 sources: CALLed subprograms, a CICS/BMS/Db2 screen, a VSAM browse, a generated web-service wrapper | **chosen** |
| Galasa SimBank (`galasa-dev/simplatform`) | EPL-2.0 | no COBOL source in the repository (a simulator; one JCL skeleton) | nothing to translate |
| Rocket / Micro Focus BankDemo | Rocket EULA ("internal demonstration purposes with other Rocket products") | 81 sources | licence does not allow redistributing results or fixtures |

MortgageApplication is small but different in kind: lower-case members, `CBL` cards starting in the sequence area,
`ID DIVISION`, a `PROGRAM-ID` without its period, group USING items, copybooks that COPY other copybooks, a symbolic map
the repository does not ship, Db2's own `SYSIBM.SYSDUMMY1`, an ESDS browsed by RBA, and one source holding nine
programs. Corpus `dbb-mortgage-application` (`tests/cobol_mainframe/corpora.json`), pinned at `ce2c1be5`.

## Ground truth

The answer key (`tests/cobol_mainframe/answer_key/dbb-mortgage-application.json`) covers 5 programs. A blind second
model (Gemini, via `agy`, given only the brief: paths in the public corpus, no key) answered all 45 census questions
the same way as the key (`cross_verify.py census`). EPSCSMRD is left out: nine sibling programs in one source, which
the key cannot yet represent (#4206). The ground-truth ledger triages the engine's 13 disagreements: 10 are the
deliberate unreferenced-by-name census (#2806), and 3 are engine defects, now filed: a qualified MOVE source's
truncation (#4204) and `MOVE ALL X'..'` (#4205).

## Translation survey

`tests/tools/det_survey.py --corpus dbb-mortgage-application`: **202 of 204 statements (99.0%) translate
deterministically.** Of 6 programs, 3 translate whole and 2 with one hole each: EPSCSMRT's dynamic `CALL
WS-CALLED-PROGRAM` and EPSMPMT's `FUNCTION ANNUITY`, in A300-TRY2, which is dead code (the survey's figure; since
#6831 the det port translates both of EPSMPMT's float COMPUTEs as IEEE binary64, an owner-stated assumption, #5867). EPSCSMRD is no longer refused (owner, 2026-12-15, #11114): it is L1, every one of its programs translates with no hole, and its LE, XML and SOAP models are ASSUMED (registers L8, X82-X86). **L1 is its ceiling** (owner, 2026-12-21, #11679): no equivalence case can run it, because it statically CALLs its sibling EPSCSMRI, whose IBM `XML PARSE` GnuCOBOL 3.1.2 does not implement, so the oracle cannot compile the source for any scenario -- not even the path that enters no converter. An oracle model of `XML PARSE` would be assumption-only and carries no L2+ claim without a per-program ruling (definition_of_done.md section 4), so the rung waits on the z/OS calibration of #6492. The ceiling is the oracle's, not a translator gap. Its
DATA DIVISION is nine programs' (read since #4245). Before the fixes below, all 6 were refused.

## Cases

| case | program | kind | result | coverage |
|---|---|---|---|---|
| `mortgage-nbrvl` | EPSNBRVL, number validator | CALL, group USING item | **proven**, 15 calls | 3/3 paragraphs, 22/22 branches |
| `mortgage-cmort` | EPSCMORT, mortgage screen | CICS, BMS (generated map), Db2 `SYSIBM.SYSDUMMY1`, CALL EPSNBRVL, LINK EPSMLIST (#4213) | **proven**, 16 scenarios (15 written, plus the automatic SQL-fault task on its SELECT, #4200); EPSMPMT, which its ENTER path reaches through EPSCSMRT, has no hole since #6831 (its float power and ANNUITY are owner-stated binary64, #5867), so the det port is no longer listed in `det_sweep_baseline.json`; the payment it reaches rests on that assumption, not on a z/OS capture | 3/6 paragraphs, 15/21 branches |
| `mortgage-mlist` | EPSMLIST, company list | CICS, BMS (generated map), an ESDS browsed by RBA (STARTBR / READNEXT ... RBA, #4213), the dataset stated by the case | **proven**, 9 scenarios (2 with injected STARTBR / READNEXT conditions) | 5/6 paragraphs, 14/15 branches |
| `mortgage-mpmt` | EPSMPMT, payment calculator | CALL, binary arguments as field values | **proven**, 11 calls, 4/4 paragraphs, 12/12 branches, under an owner-stated assumption, not a z/OS calibration (owner decision 2026-10-27, #5867): for EPSMPMT only, the `(1 + C) ** N` power (line 125) and `FUNCTION ANNUITY` (line 144, dead code) are IEEE 754 binary64 on both sides, the det port (#6831) and the oracle (a C stand-in, `equivalence_binary64.py`, #6844). z/OS would compute them in hexadecimal floating point and IBM does not document the bits of the power; no z/OS capture agrees or disagrees. Every other float power or ANNUITY stays under #4702 (real z/OS calibration only). Its `CBL NUMPROC(MIG)` compiles as NUMPROC(NOPFD) under the estate's Enterprise COBOL 6.1 (C5, #4271) | 4/4 paragraphs, 12/12 branches |

**Generated Db2 rows (#4507): nothing to prove.** EPSCMORT is the only source of the estate with an `EXEC SQL`, and its
only table is Db2's own one-row `SYSIBM.SYSDUMMY1` (A805): there is no DDL or DCLGEN to generate rows from and no seed
to vary. Its SQLCODE branches are run by the automatic SQL-fault task; +100 cannot come from the real table.
`test_the_dbb_estate_reads_no_db2_table_but_sysdummy1` fails if that stops being true.

**Not reached, and why:**
- EPSCMORT's ENTER (indicator '3') and WHEN OTHER paths LINK EPSCSMRT. EPSCSMRT CALLs EPSMPMT through a data
  name the engine does not resolve (`CALL WS-CALLED-PROGRAM`, its value from a REDEFINES table), and EPSMPMT's
  payment is computed in floating point (C6; since #6831 binary64 by owner decision, #5867, not a z/OS calibration).
  Its `NUMPROC(MIG)` is no longer the obstacle (C5, #4271).
- A company EPSMLIST lists LINKs EPSCSMRT for its payment (the same reasons), so no scenario lists one: EPSMLIST's
  A600 and the branch into it are not reached, and no record's contents reach an output. Measured 2026-10-26 (#6072):
  a tenth scenario (principal 200000.00, rate 5.000: two of the four records pass A150) with EPSCSMRT and EPSMPMT
  listed in the case runs equal on both sides (10 scenarios, 6/6 paragraphs, 15/15 branches), but the sweep then counted
  EPSMPMT's hole (`called_holes` 1), so EPSMLIST was NOT PROVEN (L1) while it LINKed a program with a hole (owner decision
  2026-10-11, #4803). That hole is closed (#6831, #5867: binary64 by owner decision), so the tenth scenario is no longer blocked by it. The RBA browse is judged by
  its outcomes there, and pinned rule by rule on both sides by `tests/cics_crucible/test_cics_runtimes.py`
  (oracle_assumptions.md X13).
- EPSCSMRD has no equivalence case and stays L1: GnuCOBOL has no LE runtime, CICS web services or XML PARSE, so no oracle can compare the assumed models (z/OS calibration, #6492).

## What it took

**Det translator:**
- Compiler-option cards are read by the engine's own card reader. A card may start in any column from 1:
  `   CBL NUMPROC(MIG)` sits in columns 4–6.
- `ID DIVISION.` reads as IDENTIFICATION DIVISION.
- A group USING item crosses a CALL as the call forge's contract DTO, through the COMMAREA codec a LINK uses: the
  callee's `handleCall(EpsNumberValidation)`, and the caller's CALL site builds the DTO from its storage and writes the
  filled object back (BY REFERENCE). `CobolRef` is imported only where a CALL passes text.

**IR:** a COPY that follows a copied elementary root inside its copybook expands as that root's siblings. EPSMTCOM
is `10 PROCESS-INDICATOR` then `COPY EPSMTINP.` and `COPY EPSMTOUT.`; the COMMAREA DTO was 1 byte and is now the whole
106-byte record.

**Harness (CICS):** the generator emits the CICS exception package only when some program throws or handles one,
and this estate has none. The CICS equivalence test now catches `CicsAbendException` only when the project has it.

**Harness:**
- A CALL case may declare a group USING item's `record`. The Java side gets a DTO built field by field and returns
  it, compared by value as a LINKed COMMAREA is. An argument may be given as field values (binary and packed inputs),
  set on the COBOL side with hexadecimal MOVEs.
- Copybooks are staged under their member names, so `COPY EPSNBRPM` finds `epsnbrpm.cpy`.
- IBM's compiler assumes the period after a `PROGRAM-ID` name; GnuCOBOL does not, so the harness supplies it.
- A screen may name a symbolic map generated from the corpus's BMS (`@bms/EPSMORT.cpy`), on both sides.
- X12 (register): EPSCMORT copies DFHCOMMAREA before it tests EIBCALEN. In its first task, the COMMAREA fields that
  came from nowhere are undefined, so they are left out and counted: 1 field.

## Issues filed

- #4204: engine MOVE truncation misses a qualified source.
- #4205: engine data moves miss `MOVE ALL X'..'`.
- #4206: the answer key can't hold multi-program sources.
- #4213: ESDS browse by RBA, which blocked EPSMLIST (modelled on both sides; mortgage-mlist proven).
