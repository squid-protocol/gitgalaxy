---
title: "06. Proving Equivalence Without a Mainframe (GnuCOBOL, Fault Injection, and Mutation Testing)"
date: 2026-12-14
description: "How we prove COBOL-to-Java equivalence locally using pinned GnuCOBOL and Db2 containers, a CICS stub, fault injection, mutation testing, and a published oracle-assumptions register."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 6
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. Oracle pins, coverage mechanics, and mutation numbers come from <a href="https://github.com/squid-protocol/gitgalaxy"><code>gitgalaxy</code></a> running against <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e">CardDemo</a> (commit <code>59cc6c2</code>).
</div>

If you translate a COBOL program to Java and run a few unit tests you wrote yourself, all you have proved is that your Java agrees with your memory of the COBOL.

To test equivalence seriously without renting an IBM z/OS LPAR for every CI commit, you need an **independent executable oracle**—and you have to be transparent about where that oracle matches a real mainframe and where it might not.

<p><a href="/blog/media/proof-ladder.gif"><img src="/blog/media/proof-ladder.gif" alt="Animation of the L0 to L5 evidence ladder on CardDemo: from inventoried COBOL, to deterministic translation with zero holes, to executed equivalence, paragraph coverage, branch coverage, and mutation testing"></a></p>
<p class="lede"><strong>Climbing the evidence ladder on CardDemo.</strong> <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md">How it is made</a>.</p>

## 1. The Three Links in Every Proof Claim

1. **IBM z/OS ≈ our oracle.** Pinned by container digest and documented in [`oracle_assumptions.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/oracle_assumptions.md).
2. **Our oracle = the Java port**, on the scenarios and faults executed.
3. **The scenarios actually exercise the program.** Measured by paragraph coverage, branch coverage, and mutation testing.

### What the Pinned Oracle Contains

| Component | Pinned Implementation | Role |
|---|---|---|
| **COBOL Compiler** | `cobc (GnuCOBOL) 3.1.2.0` (`-std=ibm -fsign=EBCDIC`) in `debian:bookworm-slim@sha256:3783cc01...` | Executes the original CardDemo COBOL |
| **CICS Runtime Stub** | `equivalence_cics.py` + `ggcics.c` | Translates `EXEC CICS` per command; wires VSAM files & alternate indexes from CSD + IDCAMS facts |
| **Db2 Database** | Real IBM Db2 Community Edition (`icr.io/db2_community/db2@sha256:2de81517...`) | Both COBOL (IBM CLI) and Java (JDBC) run SQL against the same live Db2 instance |
| **LE & DISPLAY Shims** | `tests/equivalence/le/` (`CEEDAYS`, etc.) + `ggdisplay.c` | Models Language Environment calls and IBM `DISPLAY` formatting |
| **Pinned Clock** | `COB_CURRENT_DATE` / `MainframeClock` | Freezes date/time so timestamped records match byte-for-byte |

If any container digest or harness file changes, every previously recorded evidence level is automatically flagged **stale** (`L3*`) until re-swept.

## 2. How a Side-by-Side Run Works

```text
           Same Inputs & Pinned Clock (VSAM / KSDS / COMMAREA / BMS Key / Db2 Seed)
                                   │                       │
                                   ▼                       ▼
                    Original COBOL + CICS Stub     Translated Java 17
                    (GnuCOBOL 3.1.2 + Live Db2)    (det_port + Live Db2)
                                   │                       │
                                   └───────────┬───────────┘
                                               ▼
                             Field-by-Field & Event Comparator
                     (Copybook records, CICS SEND MAP / XCTL / COMMAREA,
                      Db2 tables, SYSOUT, RETURN-CODE / ABEND)
```

## 3. Fault Injection: Where Real Differences Hide

Happy-path scenarios are easy to pass. Error paths are where translations quietly break. Our harness injects faults directly at the I/O and CICS seam—missing files (`OPEN` status `35`), `NOTFND`, `DUPKEY`, `ENDFILE`, record lock failures on `READ ... UPDATE` (which uncovered `COACTUPC`'s unhandled `COULD-NOT-LOCK-CUST-FOR-UPDATE` branch), and `ENDBR` / `INVREQ` sequences—comparing exact error messages, `FILE STATUS` / `EIBRESP`, abend codes, and rollback state.

## 4. Coverage and Mutation Testing

To reach **L3** and **L4**, every unrun branch outcome is reviewed and justified in the evidence report (for example, `COADM01C`'s `WHEN 7..10` inside a loop bounded by `VALUE 6`). Beyond branch coverage, **mutation testing** mutates the translated Java (`AOR`, `ROR`, `COR`, `NEG`, `LIT`, `DEL`, `CON`) to test the test suite itself:

| Case (`Program`) | Mutants Sampled | Killed | Stillborn | Survived | Scenario Gaps (`case_gap`) | Equivalent Mutants |
|---|---:|---:|---:|---:|---:|---:|
| `carddemo-acctview` (`COACTVWC`) | 150 (of 328) | 105 | 21 | 24 | **8** | **16** |
| `carddemo-dateutil` (`CSUTLDTC`) | 211 (of 211) | 145 | 16 | 50 | **0** | **10** |
| `carddemo-menu` (`COMEN01C`) | 150 (of 331) | 86 | 14 | 50 | **7** | **36** |

On `COACTVWC`, those 24 survivors gave us **8 concrete missing scenarios** to add and **16 equivalent mutants**—including the overwritten `"Account number not provided"` message from Post 4.

## 5. Publishing the Assumptions Register

Every known or suspected gap between our oracle and z/OS is cataloged with one of four statuses: **`MATCHED`** (configured/shimmed to IBM docs with a regression test), **`REFUSED`** (undocumented behavior stopped by name rather than guessed, such as `COACTUPC`'s trailing-blank `CEEDAYS` picture), **`DIFFERS`** (known difference like `COMP-5` endianness or 8-byte vs. 4-byte `POINTER`, explicitly noting whether any proof reaches it), or **`ASSUMED`** (believed to match IBM docs, not yet run on z/OS).

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-05-translating-to-java/">&larr; 05. Translating CardDemo to Java</a></div>
  <div><span>Next</span><a href="/blog/carddemo-07-the-hard-14/">07. The Hard 14: Assembler, Control Blocks, IMS, and MQ &rarr;</a></div>
</nav>
