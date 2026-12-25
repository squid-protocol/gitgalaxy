# HLASM + EXEC CICS & Batch S/370: the assembler path (#5859, #4510, #11938)

`gitgalaxy/tools/cobol_to_java/det/hlasm.py` lowers command-level CICS assembler (`DFHEIENT` / `EXEC CICS`,
originally built for zECS `ZECSNC.asm` and `ZECS002.asm`, #5859) and batch `CALL`able S/370 `CSECT`/`START`
subprograms (#4510, #11938) to fixed-format COBOL, which `det` translates and the GnuCOBOL harness verifies like any
other COBOL program. This page records the lowering architecture, the supported subset, what is refused by name, and
the verification status.

## Decision: a front end, not a per-program port

`gitgalaxy/tools/cobol_to_java/det/hlasm.py` **lowers** an assembler program to a fixed-format COBOL program.
`det/source.py` (`assembler_lowered`, called from `program_lines`) then hands that program to the translator like
any other. This follows the BLL precedent (X56, `bll.lower_text`): the COBOL program is the one both sides read. In
slice 2 the GnuCOBOL oracle will read it too. So every EXEC CICS command reuses the existing translation, stub and
Java runtime, and nothing in the translator learns assembler.

A program is lowered whole or refused whole. Anything outside the subset raises `hlasm.Refused`, which names the
construct and its line. `source.py` turns that into the #5121 refusal shape:
`<file>:<line>: CICS Assembler not supported (DFHEIENT): outside the HLASM lowering's subset (#5859): <construct> at line N`.
`refusal_map.json`, `cics_census.error_key` and the #5121 tests all match that shape.

## References (IBM is the reference)

- z/Architecture Principles of Operation, SA22-7832. Chapter 7 gives the instruction semantics and the condition
  code each instruction sets.
- HLASM Language Reference, SC26-4940. It covers DS / DC, boundary alignment, length attributes, EQU and
  continuation rules.
- CICS Application Programming Reference. It covers DFHEIENT, DFHEISTG, DFHEICAP, the DFHEIBLK fields, and the
  command options.

## Subset (command-level CICS #5859 + batch S/370 expansion #4510 / #11938)

Statement reading and column-72 continuation joining go through the shared HLASM statement reader
`gitgalaxy/core/hlasm_statements.py` (#11944), with `COPY` expansion (`copy_dirs`, up to 16 levels).

| Area | Accepted | Lowered as |
|---|---|---|
| Entry & linkage | CICS `DFHEIENT CODEREG= DATAREG= EIBREG=`; batch `CSECT` / `START` with OS/360 save-area linkage (`STM`/`LM 14,12,12(13)`, `SAVE DS 18F`; `LM 14,12` reloads R15, so the return code is set after it with `SR`/`XR 15,15` or `LA 15,n`, or kept with `L 14,12(,13)` + `LM 0,12,20(13)`; any other return is refused), `BALR`/`BASR Rn,0` + `USING *,Rn` base setup, and `R1` DSECT parameter loading (`L Rn,4*k(R1)`) | `PROGRAM-ID`; `PROCEDURE DIVISION USING ...` + `MOVE HL-R15 TO RETURN-CODE` / `GOBACK` in batch mode; entry/base registers and `R13` are reserved |
| Storage & overlays | `DSECT`, `DS`/`DC` of `C`, `X`, `H`, `F`, `D`, `P` (`COMP-3`, 1..16B), `Z` (`DISPLAY`, 1..16B); `0CLn`/`0PLn`/`0ZLn` groups; `DS 0F/0H/0D`; `nCLm`/`nXLm` copies; aligned `DS nF`/`nH`, `DC nF/nH'v'`, `DC F/H'v1,...'` arrays (`OCCURS`); `ORG SYM[+d]` / bare `ORG` (`REDEFINES`); multi-DSECT `USING`/`DROP` rebinding (slot reuse, same-slot/COMMAREA overlays, `LA`+`USING`+`DROP` buffer views) | see Storage below; incompatible binary/byte overlays and unclosed groups are refused by name |
| Symbols | `EQU n`, `EQU *`, `EQU *-sym` (a length) | a constant, code label, or DSECT alias |
| Load / store | `L`, `LH`, `LR`, `LTR`, `ST`, `STH`, `LA` (constant `0..4095`, `d(,Rm)`, or symbol), `IC`, `ICM`, `STCM`; constant-offset (`ARR+4`) and indexed (`ARR(Rx)`) access on `F`/`H` arrays | `MOVE` / 32-bit wrap; `STH` is `MOD(r + 32768, 65536) - 32768`; array indexing emits runtime bounds and alignment guards |
| Binary arithmetic & bitwise | `A`/`AR`/`AH`, `S`/`SR`/`SH`, `M`/`MR`/`MH`, `D`/`DR` (even/odd register pairs with S0C6 odd-reg refusal & S0C9 divide-by-zero / 32-bit quotient-overflow guards), `N`/`NR`, `O`/`OR`, `X`/`XR` (including `XR Rn,Rn`), `TM`, `OI`/`NI`/`XI` | exact 32-bit wrap (`A`/`S`/`MH`), exact 64-bit signed arithmetic via `HL-PT`/`HL-PQ`/`HL-PR` (`M`/`D`), 32-bit bitwise loop (`N`/`O`/`X`), and byte bit tests (`TM`/`OI`/`NI`/`XI`) |
| Shifts | `SLL`, `SRL`, `SLA`, `SRA`, `SLDL`, `SRDL`, `SLDA`, `SRDA` (immediate `k` and dynamic `d(Rb)` `& 63` shift counts) | logical and arithmetic 32/64-bit shifts; `SRA`/`SRDA` floor-division sign extension (CC 0/1/2); `SLA`/`SLDA` sign-bit preservation and bit-1 overflow (CC 0/1/2/3 via `HL-CC`) |
| Packed & zoned decimal | `PACK`, `UNPK` (`Z`, and fused `UNPK` + `OI dst+(L1-1),X'F0'` to `C`), `ZAP`, `AP`, `SP`, `CP`, `MP` (leading-zero S0C7 guard), `DP` (`REDEFINES` quotient/remainder overlays + S0C9/S0CB guards), `CVB` (S0C9 guard), `CVD`, `=P'...'` literals | `COMP-3` / `DISPLAY` arithmetic with exact POPS CC 0/1/2/3 (`HL-OV`, all 16 `BC` masks) |
| Move, scan & variable-length | `MVC`, `MVI`, `XC X,X`, `TR`, `TRT` (256-byte table + `R1`/`R2` + CC 0/1/2), `MVCL` (pad byte + destructive-overlap CC 3), `CLCL` (unsigned compare + register advance), `EX` for standard SS idioms (`MVC`, `CLC`, `TRT`, `TR`, `OC`, `XC`, `PACK`), exact-length `=C`/`=X` literals | `MOVE` / byte loops; overlapping static `MVC` and literal-pool over-reads (e.g. CardDemo `COBDATFT.asm`) are refused |
| Address model (3b) | `LA Rn,sym[+d]`, `LA Rn,d(,Rm)`; `d(Rm)` / `d(,Rm)` / `d(l,Rm)` and `SYM(Rx)` on `CLI`, one-byte `MVC`, `IC`, `ICM`, `CLM`, `STCM`, `TR`, `TRT`, `EX` | `region * 65536 + offset`; dereference via `EVALUATE` with bounds/writability guards (`ASRA` in CICS, `RETURN-CODE 16 GOBACK` in batch) |
| Compare | `CLC`, `CLI`, `CLM`, `C`, `CR`, `CH`, `CP`, `OC X,X` | condition on the next conditional branch(es); EBCDIC/ASCII high-low collation on `C` fields is refused |
| Branch, loops & calls | `B`, `BC`, extended branches (`BE`..`BNO`, `NOP`, `BR`, `NOPR`), chained unlabeled conditional branches, `BAS`, `BAL`, `BALR`, `BASR`, `BCR 15`, `BCT`, `BCTR` (including `BCTR Rn,0`), `BXH`, `BXLE`, `CALL sub,(p1,...)[,VL]`, `L R15,=V(sub)` / `DC V(sub)` + `LA R1,PLIST` (`DC A(...)`) + `BALR`/`BASR 14,15` | `GO TO`, two-pass `GO TO ... DEPENDING ON` return dispatch, `CALL 'SUB' [USING ...]` + `MOVE RETURN-CODE TO HL-R15` |
| CICS | `EXEC CICS ...` with operands that are symbols, EIB fields, literals or numbers | `EXEC CICS ... END-EXEC` |
| Ignored | `AMODE`, `RMODE`, `PRINT`, `LTORG`, `END`, `EJECT`, `SPACE`, `TITLE`, unnamed branch-around `DC` | nothing |

Anything outside this subset is refused by name (`hlasm.Refused`), including:

- macro-level CICS (`DFHPC`/`DFHFC`/`DFHTC`), general user macro expansion (`MACRO`/`MEND`), and `EXEC SQL`/`EXEC DLI` in HLASM;
- EBCDIC/ASCII high-low collation on character fields (`CLC`, `CLI`, `CLM`, `EX CLC`), unnormalized `UNPK` into `C` without sign-normalizing `OI X'F0'`, and literal-pool over-reads;
- binary arithmetic overflow CC 3 (`BO`/`BNO` after `A`/`AR`/`AH`/`S`/`SR`/`SH`), dynamic `CALL (15)` / untracked `R1` external calls, and odd registers on even/odd pair instructions (`M`/`MR`/`D`/`DR`/`SLDL`/`SRDL`/`SLDA`/`SRDA`/`MVCL`/`CLCL`);
- arithmetic/bitwise/shift/loop/branch operations on `addr_regs` or V-con registers, `ORG` or `USING` overlays mixing binary/decimal and character/hex bytes, stores into constants or the EIB, and references to a DSECT after `DROP`.

## Storage model

- Each DSECT is laid out with HLASM boundary alignment: H to 2 bytes, F to 4, D to 8. The bytes alignment skips
  become a `FILLER`, so offsets inside a group or the COMMAREA are HLASM's.
- Every symbol keeps its offset and its length attribute.
- A `0CLn` symbol is a group over the fields it covers. Fields that do not cover it exactly are refused.
- `DFHEISTG` becomes WORKING-STORAGE.
- The DSECT that a `USING` binds to the register loaded by `L Rn,DFHEICAP` becomes `LINKAGE DFHCOMMAREA`.
- EIB fields are DFHEIBLK's, supplied by the CICS translation (`EIBCALEN`, `EIBTRNID`, `EIBRESP`, ...).
- H becomes `S9(4) COMP-5`; F becomes `S9(9) COMP-5`. C and X become `PIC X(n)`.
- An `XL8` that a `DCOUNTER` option names is an unsigned doubleword, `9(18) COMP-5`. A value past 18 digits is refused.
- Registers are fullword binary cells `HL-Rn`. The entry registers and R13 are reserved: using one as a work
  register is refused.
- Code addresses are opaque return ids. `BAS` stores the id of its return point. `BCR 15,Rn` dispatches with
  `GO TO ... DEPENDING ON`. An id no `BAS` stored is a branch to an address the program never took, so it is a
  program check: `ABEND ABCODE('ASRA')`.

## Address model (slice 3b)

- Only a symbol whose address an `LA` takes becomes a region (found by a prescan); the region is its top-level unit: a
  01 of DFHEISTG or of the CSECT, or the whole COMMAREA. Region ids count from 1 in order of first use.
- An address is `region * 65536 + offset` in the register (a fullword). `LA Rn,d(,Rm)` is `MOD(Rm + d, 2**31)`, the
  31-bit address wrap (POPS, LOAD ADDRESS). No other arithmetic on an address is accepted (assumption 4).
- A dereference runs `DIVIDE Rm BY 65536 GIVING HL-RG REMAINDER HL-OF`, `EVALUATE HL-RG` over the regions, a range guard
  per region, then reference modification `REGION(HL-OF + 1:n)`. An address outside every region, past a region's end,
  or a store into a CSECT (constant) region is `EXEC CICS ABEND ABCODE('ASRA') NODUMP`: the program check on z/OS
  (assumption 5).
- A region holding a binary field (H, F, D) or a valued C constant is refused: its bytes differ between the COBOL cell
  and z/OS (little endian; ASCII vs EBCDIC). An X-valued table (`B64XLT`, 256 bytes) is accepted.
- A byte becomes a number through `HL-W2` / `HL-N` (a 2-byte big-endian binary over `HL-HI`, `HL-LO`): `FUNCTION ORD`
  is not in the det translator.
- `IC` replaces the low 8 bits of the register and keeps the rest. `STCM` takes the bytes the mask names (bit 8 is the
  high byte of the low 32 bits) and stores them side by side. `TR` replaces each byte by the table byte it indexes
  (up to 16 bytes). `SLL` is a wrapping 32-bit logical left shift; `SLDL` shifts the even/odd pair as one 64-bit value
  (an even register with a free odd partner, a count 1 to 31). `CLI` against a `C` literal compares the cp037 byte.
- Every generated line must end by column 72; a longer one is refused (it would be silently cut).

## Condition code

The condition code is resolved statically, with no CC cell. A conditional `BC` must directly follow the instruction
that sets the CC; otherwise it is refused. The POPS outcomes are:

| Setter | CC 0 | CC 1 | CC 2 |
|---|---|---|---|
| `CLC`, `CLI` (logical) | equal | first low | first high |
| `CH` (arithmetic) | equal | register low | register high |
| `OC X,X` | zero | nonzero | (none) |

- The mask's taken set (bits 8, 4, 2, 1 for CC 0 to 3), intersected with the CCs the setter can produce, becomes
  one COBOL relation.
- A logical compare whose high / low outcome the mask separates is **refused**. GnuCOBOL collates in ASCII while
  z/OS collates in EBCDIC, so only equal / not-equal is exact.
- Masks 0 and 15 are `CONTINUE` and `GO TO`.

Each lowered paragraph ends in a period. Without one, the det parser reads the next paragraph header as a `GO TO`
operand.

## Assumptions (stated, not proven)

1. **The oracle proves the det port, not the lowering.** GnuCOBOL plus the CICS stub runs the *lowered* program, the
   same common mode as X56. The lowering's fidelity rests on the per-instruction POPS unit tests
   (`tests/cobol_mainframe/test_hlasm_lowering_5859.py`). Slice 4 adds an independent interpreter cross-check (`tests/tools/hlasm_interp.py`, `tests/cobol_mainframe/test_hlasm_interp_5859.py`): it covers the branch conditions, ZECS002's end states and (slice 5) ZECSNC's 7 scenarios, not every instruction against GnuCOBOL (see slice 4 below; register X74).
2. **DFHEISTG initial contents.** IBM does not initialise DFHEISTG. The lowering leaves WORKING-STORAGE without
   `VALUE`, so its content is the runtime's initial fill. Slice 1 does not refuse a read before write. A case (slice 2)
   must state the fill it relies on.
3. **Character data is compared for equality only**, as for the COBOL cases: the EBCDIC vs ASCII question is not
   raised by `=` / `NOT =`.
   At a COBOL -> HLASM LINK boundary (#6839, ZECS001 LINKs ZECS002) the lowered program reads its data as EBCDIC by
   content: `B64XLT` is indexed by the cp037 code point, `CLI X'7E'` is EBCDIC `=`, and `TR ... A_TO_E` makes the
   decoded user id EBCDIC. So the `zecs-zecs001` auth scenarios state each field in the code page z/OS holds it in, the
   code page of what it is compared with: the Authorization value after `Basic ` as cp037 bytes (CICS converts the
   header before `WEB READ HTTPHEADER`), the ZC01SD template's user id in cp037 (compared with ZECS002's `CA-USERID`),
   its access word in the program's own code page (compared with ZECS001's literals). Residual risk: a re-hosted port
   receives Unicode headers, and its EBCDIC-table ZECS002 would mis-decode them. That is a migration gap, not an
   equivalence one.
4. **The address representation is opaque.** No program arithmetic on a code or data address is accepted.
5. **An address outside our storage abends `ASRA`.** On z/OS it may name other storage or take a different program check;
   a case must not rely on it. Which region numbers an address carries is not observable by the program.

## Status

- ZECSNC lowers whole. Since slice 2a it has 1 hole left, in `det/cics.py` option modelling:
  - `WRITE OPERATOR ... TEXTLENGTH ROUTECODES NUMROUTES EVENTUAL`.

  `ABEND ... NOHANDLE` is modelled (IBM lists no ABEND condition, so it suppresses nothing). ZECSNC is still L0.
- ZECS002 lowers whole since slice 3b (the address model), 1181 COBOL lines, and translates whole since slice 3c
  (`EXEC CICS VERIFY PASSWORD`, register X32; `det_survey` zecs: 7 of 7 whole, all compile). Since 3d it has the
  `zecs-zecs002` equivalence case (11 scenarios, the VERIFY verdict keyed by `userid_hex`) and is proved against GnuCOBOL
  plus the stub; ZECSNC has `zecs-zecsnc` (7 scenarios).
- ZECS001's `1500-AUTHENTICATE` LINKs the lowered ZECS002 (#6839): `zecs-zecs001` lists it under `programs`, and det_port
  gives an HLASM LINK target the translator's own service stub as it does a main HLASM program. 8 auth scenarios reach
  1500-EXIT, 1600-USER-ACCESS and 1610-SCAN-ZCXXSD (the four access arms, no access, user not listed, VERIFY NOTAUTH,
  an invalid encoding), proved on both legs. Code page at the boundary: assumption 3.
- Slice 4 (partial): `tests/tools/hlasm_interp.py` interprets the subset from the Principles of Operation alone (EBCDIC
  storage, 32-bit registers, a real condition code, EXEC CICS as recorded events) and shares nothing with `det/hlasm.py`.
  The test compares (a) every `CH` mask of the lowering's branch condition with the interpreter, over boundary operand
  pairs (masks 1 and 14 are refused by name), (b) per-instruction semantics the Base64 decoder leans on, and (c) ZECS002's
  end COMMAREA and CICS event sequence for all 11 scenarios with the GnuCOBOL run of the lowering. One difference
  surfaced: the lowering stores `MVC CA_RC,=C'00'` as ASCII text (z/OS stores EBCDIC `F0F0`); same characters, other
  encoding, the known cost of assumption 3. Everything else in the end COMMAREA is byte-identical.
- Slice 5: the same comparison for ZECSNC's 7 scenarios (events, payload text, counters created; ABEND codes for EIBCALEN
  1, 4, 9), plus the ROUTECODES / NUMROUTES the stub does not record. The interpreter gained DEFINE DCOUNTER name rules,
  the WRITE OPERATOR routecodes, a DFHEISTG fill fact, and two fixes (FORMATTIME, `D(L)` lengths). Register X74.
- Slice 6: the per-instruction differential against `cobc` (item 4 below): 71 snippets, 0 differences.
- Slice 7: the same differential over storage bytes: 97 more snippets (168 in all, 0 differences). `MVC` (lengths 1-8, offsets,
  the `=C` literal), `XC`, `OC X,X` (a halfword / fullword zero test), `CLC` / `CLI` (equal / not equal), `STCM` (all 15
  masks, and at an offset), `IC` (a byte, and `IC R,TBL(R)`), `TR` (1, 3, 8 bytes over a 256-byte table). The fields' bytes
  are compared raw for binary data, and as characters for text (the interpreter is EBCDIC, the lowering ASCII: assumption 3),
  so a text case keeps to letters. The lowering refuses `BC` high / low after `CLC` / `CLI` by name, because EBCDIC and ASCII
  collate differently; a test pins that refusal. No defect surfaced in the lowering or the interpreter.
- Slice 8: the branch-and-link and fullword instructions (13 more snippets, 181 in all, 0 differences). `BAS` / `BCR 15,R14`
  (one call, two calls, a nested call that saves R14 with `ST` and reloads it with `L`), `BCR 0` (no branch), `BC` masks 0 and 15,
  and an `ST` / `L` round trip over six words including the sign bit. R14 is never compared (an address in the interpreter, a
  return index in the lowering: assumption 4); the cases observe the path taken and the register `L` reloads. The bytes of a
  stored fullword are not compared: the lowering keeps `F` as a native binary item (other byte order), and it refuses every
  byte access to one (`MVC`, `STCM`, `IC`, `CLC` before a `BC`); a test pins those refusals. No defect surfaced.
- Slice 9: the estate census (`tests/cobol_mainframe/test_hlasm_estate_census_5859.py`). Every `.asm` in a burned estate is
  either lowered (ZECS002, ZECSNC: opcodes inside `hlasm.SUBSET`) or a named library model (CardDemo's `COBDATFT.asm` and
  `MVSWAIT.asm`: batch routines COBOL CALLs, modelled by runtime code, oracle A1 and `Mvswait.java`; CardDemo's
  `COBDATFT.asm` has literal-pool over-reads that `det/hlasm.py` faithfully refuses by name).
- **HLASM expansion (#4510, #11938, #11944):**
  - Shared statement reader (`gitgalaxy/core/hlasm_statements.py`, #11944) wired into all five product callers.
  - HLASM DSECT layout engine (`tests/tools/hlasm_dsect.py`, SC26-4940), `@dsect` input generation, field-by-field
    diffing, and committed DSECT-driven CICS cases `zecs-zecsnc-generated` and `zecs-zecs002-generated` (#11924).
  - MVS 3.8J `IFOX00`/`IEWL` batch HLASM runner (`tests/tools/box/mvs38j/hlasm.py`, #11925), run live for the
    batch case; the record is `tests/equivalence/hlasm/datfmt/mvs38j_probe.json` (MVS 3.8J under Hercules, not z/OS; no IBM
    endorsement). z/OS capture
    remains #4050.
  - The differential's snippets also run on that box (`tests/tools/box/mvs38j/snippets.py`, record
    `tests/equivalence/hlasm/snippets/mvs38j_probe.json`; the four using `BAS` / `BASR` cannot). Every one agrees with
    the interpreter except `SLA` by 32 or more, where the emulator behaves as if the count were taken modulo 32;
    IBM's manual takes the count from six bits (0 to 63), and the lowering follows the manual.
  - Batch `CSECT` lowering & core S/370 ops (#11931), packed & zoned decimal + `CVB`/`CVD` (#11939), variable-length
    moves, scans & byte-mask ops (`EX`/`TRT`/`MVCL`/`CLCL`/`ICM`/`CLM`, #11945), fullword multiply/divide, register
    bitwise, remaining shifts & loops (`M`/`MR`/`MH`/`D`/`DR`/`N`/`O`/`X`/`SLA`/`SRA`/`SRL`/`SLDA`/`SRDA`/`SRDL`/
    `BCTR`/`BXH`/`BXLE`/`BALR`/`BASR`, #11958), and subprogram `CALL`, aligned `DS nF`/`nH` arrays (`OCCURS`), `ORG`
    overlays (`REDEFINES`) & multi-DSECT `USING`/`DROP` rebinding (#11963).
  - Independent POPS differential (`tests/tools/hlasm_diff.py` vs `tests/tools/hlasm_interp.py`): **341/341**
    boundary snippets agree against GnuCOBOL (0 differences).
  - Committed batch HLASM equivalence case `tests/equivalence/carddemo-datfmt-hlasm/` (`DATFMT.asm` + CardDemo's
    `app/maclib/COCDATFT.mac`): lowered whole, translated with 0 holes (`det_port.py`), and executed equivalent on
    9/9 calls with 4/4 paragraphs and 10/10 branches covered (`det_sweep_coverage/carddemo-datfmt-hlasm.json`).
- The ladder report keeps both programs in the fixed 129-program denominator. ZECS002 is listed apart in the "refused
  whole: not COBOL" row of the progress page (`tests/tools/ladder_exclusions.py`, #5280), so it is not read as COBOL
  translator work; the page reports the entry as stale once it leaves L0. ZECSNC has no entry: it lowers and
  translates, so it is core work counted in the reachable denominator.

## Remaining slices

1. **2a-2:** `WRITE OPERATOR` `TEXTLENGTH`, `ROUTECODES` + `NUMROUTES`, `EVENTUAL`: the registry, `det/cics.py`, `CicsTask`, the stub
   (`ggcics.c` `GGCWTO`) and a register X32 entry. This takes ZECSNC to L1.
2. **2b (done) and 2c (done):** an untyped COMMAREA for a case with no layout: a scenario's `"commarea_hex"` is the exact
   bytes the caller passed (EIBCALEN is their count; `commarea.exact` on the stub side, a `byte[]` on the port's).
   ZECSNC scenarios: EIBCALEN 0 (terminal), 8 (non-terminal start), and 1, 4 and 9 (ABEND). The end-state COMMAREA of a
   non-linked program is not compared (nothing observes it). The case is `tests/equivalence/zecs-zecsnc/`; the X register
   entry for assumption 1 is X74 (slice 5, done).
3. **3a (done):** duplicated `C` / `X` storage, `SR Rn,Rn`, `XC X,X`, `BCT`, the `=C'..'` literal move.
   **3b (done):** the address model (above). **3c (done):** `EXEC CICS VERIFY PASSWORD` (registry, `det/cics.py`,
   `CicsTask.verifyPassword`; a column-15 EXEC CICS continuation in the front end). **3d:** the stub's `GGCVER` in `ggcics.c`, the
   fault-plan validation in `equivalence_cics_faults.py`, and the `zecs-zecs002` equivalence case.
4. **4 (done, above):** the interpreter cross-checks ZECS002 and ZECSNC (slices 4, 5). Slice 6 adds the per-instruction
   differential: `tests/tools/hlasm_diff.py` runs 71 boundary snippets (LA, SLL, SLDL, SR, BCT, STH, CH with eight masks
   branch masks) through the interpreter and, lowered, through `cobc` in the pinned oracle image (one container);
   registers agree on all 71, zero differences. Slice 7 (done) adds the storage-byte instructions and slice 8 (done) the linkage and fullword ones (above).
   Not built, on purpose: `MVI` (outside the subset), high / low collation after `CLC` / `CLI` (refused by name), and a general
   assembler path for non-zECS programs. No burned program needs them (slice 9 pins that).

## Boundary siblings of #6839 (#7011)

- **Linked coverage and parity for a lowered target: done.** `cobol_coverage.run_coverage` measures an HLASM program as its
  lowered COBOL (#6839) and `det_parity` counts it the same way (#7072, #7096), so `linked.ZECS002` under `zecs-zecs001`
  is 22/24 paragraphs, not 0/0 (pinned in `tests/tools/test_det_coverage_ledger.py`).
- **ZECSNC as a START target: no burned program starts it.** The estate's only STARTs are ZECSPLT's `ZX<id>`, ZECS000's
  own transaction and ZECSNC's `ZX<id>`; there is nothing to prove from a COBOL case
  (`test_no_burned_program_starts_zecsnc`, `test_hlasm_lowering_5859.py`).
- **ZECS001 line 854 false arm: closed** by the two scan-bound scenarios (#7092).
- **Code page for a re-hosted HLASM program:** frontier, mapped only (assumption 3 above).
