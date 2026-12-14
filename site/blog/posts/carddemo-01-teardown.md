---
title: "01. CardDemo Teardown: Inside AWS's Mainframe Sample App"
date: 2026-12-14
description: "Putting AWS CardDemo on the workbench: 329 artifacts across 9 languages, online CICS screens, nightly batch, shared-data interdependencies, and what GitGalaxy recovers in 2.4 seconds without a compiler."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 1
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. Every file count, line number, and scan metric comes from <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>) and a full-precision GitGalaxy scan.
</div>

If you want to test a mainframe modernization tool—a scanner, a COBOL-to-Java translator, or an equivalence harness—you eventually land on **AWS CardDemo**.

CardDemo is an Apache-2.0 credit card management application built by AWS specifically to exercise discovery, migration, and refactoring tools. It is small enough to fit in a single repository, yet realistic enough that it doesn't let you cheat by treating "a mainframe app" as a folder of standalone COBOL files.

Before we talk about Day-1 scoping, dependency graphs, or translating it to Java, let's put CardDemo on the workbench, open the chassis, and see what is actually inside.

## 1. What Is Actually in the Repository?

People tend to call CardDemo "a COBOL repo." On disk, COBOL programs are less than a seventh of the files.

At commit `59cc6c2`, the repository holds **329 Git-tracked artifacts** organized into one core application (`app/`) and three optional extension modules:

| Subsystem | Path | What It Adds |
|---|---|---|
| **Core Online & Batch** | `app/` | 31 COBOL programs, 17 BMS screens, 38 JCL jobs, 2 HLASM routines, VSAM KSDS files with alternate indexes |
| **Transaction Type Mgmt (Db2)** | `app/app-transaction-type-db2/` | 3 COBOL programs (`COTRTLIC`, `COTRTUPC`, `COBTUPDT`), 2 BMS screens, Db2 DDL, DCLGENs, SQL cursors, load/extract JCL |
| **Pending Authorizations (IMS + Db2 + MQ)** | `app/app-authorization-ims-db2-mq/` | 8 COBOL programs, 2 BMS screens, 8 IMS DBD/PSB definitions, Db2 fraud table, MQ request/response triggers, purge batch |
| **Account Extraction (VSAM + MQ)** | `app/app-vsam-mq/` | 2 COBOL programs (`COACCT01`, `CODATE01`) serving date and account lookups over MQ |

Counted by artifact type across the whole repo:

| Artifact Type | Count | Role |
|---|---:|---|
| **Copybooks (`.cpy`)** | 62 | Shared record layouts, CICS `COMMAREA`, BMS map structures, common utility snippets |
| **JCL Jobs & PROCs (`.jcl`, `.prc`)** | 61 | Batch job streams (55 JCL, 6 PROCs), VSAM `IDCAMS`, `SORT`, Db2/IMS utilities, compile steps |
| **COBOL Programs (`.cbl`)** | 44 | 25 online CICS programs, 19 batch/utility programs |
| **BMS Maps (`.bms`)** | 21 | 3270 green-screen UI layouts (fields, cursor positions, color/highlight attributes) |
| **Sample Data (`.ps`, `.txt`, etc.)** | 23 | Fixed-width fixtures in both **EBCDIC** (`app/data/EBCDIC/`) and **ASCII** (`app/data/ASCII/`) |
| **Db2 Artifacts (`.ddl`, `.dcl`, `.ctl`)** | 17 | Table schemas, COBOL host-variable DCLGENs, load/unload control cards |
| **IMS Definitions (`.dbd`, `.psb`)** | 8 | Hierarchical database and program specification blocks |
| **CICS CSD (`.csd`)** | 4 | Resource definitions wiring transaction IDs (`CC00`, `CM00`, `CAUP`...) to programs, mapsets, and files |
| **Assembler & Macros (`.asm`, `.mac`)** | 4 | `COBDATFT.asm` (date reformatting) and `MVSWAIT.asm` (batch sleep/wait timer) |
| **Schedulers (`.controlm`, `.ca7`)** | 2 | Batch scheduling exports for Control-M and CA-7 |

Notice what is *not* in that table: there is no unit-test suite. Like most legacy mainframe estates, the contract lives in the copybooks, the JCL, the CICS definitions, and the behavior of the running programs.

## 2. How CardDemo Works

CardDemo splits cleanly into two worlds that share the same data files: an **online CICS world** for interactive 3270 terminals, and a **nightly batch world** orchestrated by JCL.

### The Online CICS World (Pseudo-Conversational Screens)

Every interactive session starts at CICS transaction `CC00` (`COSGN00C`), the sign-on screen. It checks credentials against the `USRSEC` VSAM file and hands control—via `EXEC CICS XCTL`—to either the **User Menu** (`CM00` / `COMEN01C`) or the **Admin Menu** (`CA00` / `COADM01C`).

Because CICS is **pseudo-conversational**, a program does not sit idle waiting for a human to type. It sends a 3270 map (`SEND MAP`), saves its state into a shared byte buffer called `CARDDEMO-COMMAREA` (`app/cpy/COCOM01Y.cpy`), and exits (`RETURN TRANSID(...) COMMAREA(...)`). When the user presses Enter or a PF key, CICS starts a fresh task and hands the `COMMAREA` back.

```text
                      ┌──────────────────────────────┐
                      │   CC00: COSGN00C (Sign-On)   │
                      │         Reads USRSEC         │
                      └──────┬────────────────┬──────┘
           Regular User (XCTL)                Admin User (XCTL)
                     ▼                                ▼
     ┌───────────────────────────────┐  ┌──────────────────────────────┐
     │  CM00: COMEN01C (Main Menu)   │  │ CA00: COADM01C (Admin Menu)  │
     │       11 User Options         │  │       6 Admin Options        │
     └───────────────┬───────────────┘  └──────────────┬───────────────┘
                     │                                 │
     ┌───────────────┴──────────────────┐   ┌──────────┴───────────────┐
     │ Core User Screens (VSAM KSDS)    │   │ Core Admin (USRSEC)      │
     │  • CAVW: COACTVWC  Account View  │   │  • CU00: COUSR00C  List  │
     │  • CAUP: COACTUPC  Account Upd   │   │  • CU01: COUSR01C  Add   │
     │  • CCLI: COCRDLIC  Card List ──► │   │  • CU02: COUSR02C  Upd   │
     │  • CCDL: COCRDSLC  Card View     │   │  • CU03: COUSR03C  Del   │
     │  • CCUP: COCRDUPC  Card Update   │   │                          │
     │  • CT00–02: COTRN00C/01C/02C     │   │ Optional: Db2 Tran Types │
     │  • CR00: CORPT00C  (INTRDR JCL)  │   │  • CTLI: COTRTLIC  List  │
     │  • CB00: COBIL00C  Bill Pay      │   │  • CTTU: COTRTUPC  Edit  │
     │                                  │   └──────────────────────────┘
     │ Optional: IMS + Db2 + MQ         │
     │  • CPVS: COPAUS0C  Auth Summary  │   Headless MQ Services:
     │  • CPVD: COPAUS1C  Auth Detail   │    • CDRA: COACCT01 (VSAM-MQ)
     │  • CP00: COPAUA0C  MQ Processor  │    • CDRD: CODATE01 (VSAM-MQ)
     └──────────────────────────────────┘
```

### The Nightly Batch Pipeline

At night, the batch stream closes the VSAM files to CICS (`CLOSEFIL`), refreshes reference datasets, posts the day's incoming transactions, calculates interest, generates reports and customer statements, rebuilds alternate indexes, and reopens the files to CICS (`OPENFIL`):

```text
  CLOSEFIL ──► IDCAMS / Db2 Extract ──► CBTRN01C (Validate Daily Trans)
  (Close CICS)   (Refresh Ref Files)                 │
                                                     ▼
                                       POSTTRAN: CBTRN02C
                                       • Post to TRANSACT
                                       • Update ACCTDAT & TCATBALF
                                       • Write DALYREJS
                                            │             │
                                            ▼             ▼
                                  INTCALC: CBACT04C    TRANREPT: CBTRN03C
                                  (Monthly Interest)   (Daily Tran Report)
                                            │
                                            ▼
                                  COMBTRAN (SORT) ──► CREASTMT: CBSTM03A/B
                                                      (Text + HTML Statements)
                                                               │
                                                               ▼
                                       TRANIDX + OPENFIL ──► CBPAUP0J (IMS Purge)
```

A few batch programs reach outside vanilla COBOL: `CBACT01C` calls the HLASM routine `COBDATFT`, `COBSWAIT` calls `MVSWAIT`, and `CBSTM03A` dereferences z/OS system control blocks (`PSA`, `TCB`, `TIOT`) through COBOL `POINTER`s to inspect its own DD allocations.

### Where Online and Batch Meet: Shared-Data Interdependencies

On paper, CardDemo looks modular: separate online CICS programs for accounts, cards, transactions, and bill pay, plus separate batch jobs for posting, interest, and statements. In practice, **almost everything is tightly coupled through the same shared VSAM files and fixed-byte copybooks**:

```text
  Online CICS Programs                     Nightly Batch Programs
  ────────────────────                     ──────────────────────
  COACTVWC / COACTUPC (Account)            CBTRN01C / CBTRN02C (Post)
  COCRDLIC / SLC / UPC (Cards)             CBACT04C (Interest Calc)
  COTRN00C–02C & COBIL00C (Tran/Bill)      CBTRN03C & CBSTM03A (Rpt/Stmt)
                │                                        │
                └───────────────┬────────────────────────┘
                                ▼
              ┌────────────────────────────────────────────┐
              │       Shared VSAM KSDS & Copybooks         │
              │  • CUSTDAT  (500B)  CVCUS01Y               │
              │  • ACCTDAT  (300B)  CVACT01Y               │
              │  • CARDDAT  (150B)  CVACT02Y               │
              │  • CARDXREF  (50B)  CVACT03Y  (+ CXACAIX)  │
              │  • TRANSACT (350B)  CVTRA05Y               │
              │  • TCATBALF  (50B)  CVTRA01Y               │
              │  • DISCGRP   (50B)  CVTRA02Y               │
              └────────────────────────────────────────────┘
```

Every record layout is fixed-byte, with packed decimal (`COMP-3`) and zoned overpunch signs embedded directly in the bytes. That shared-data architecture creates four layers of complexity:

1. **Multiple writers, no database schema enforcement.** `ACCTDAT` (`CVACT01Y.cpy`) is updated interactively by `COACTUPC` and `COBIL00C`, *and* updated in batch by `CBTRN02C` and `CBACT04C`. `TRANSACT` (`CVTRA05Y.cpy`) is written by both online screens (`COTRN02C`, `COBIL00C`) and batch jobs (`CBTRN02C`, `CBACT04C`), then merged by `COMBTRAN` (`SORT`) before `CBTRN03C` and `CBSTM03A` read it. Referential integrity across `CUSTDAT`, `ACCTDAT`, `CARDDAT`, and `CARDXREF` (`CXACAIX`) is maintained purely by convention.
2. **Online and batch contend for the same files.** Because CICS and batch jobs cannot safely update the same VSAM clusters simultaneously, CardDemo's nightly batch stream brackets itself with `CLOSEFIL`, runs updates, rebuilds alternate indexes (`TRANIDX`), and runs `OPENFIL`.
3. **Copybook drift breaks silently.** Because each program compiles its own view of the bytes from a copybook (or a local copy of a record layout), changing a single field offset ripples across every online and batch consumer.
4. **Even adding a modern database creates sync glue.** In CardDemo's optional Db2 module (`app-transaction-type-db2`), online admin screens edit transaction types in Db2 tables, **but nightly batch still reads VSAM**—so `TRANEXTR` (`DSNTIAUL`) dumps Db2 back into flat VSAM files (`TRANTYPE`, `TRANCATG`) every night so the rest of the pipeline keeps working.

This is why "just rewrite one screen as a microservice" rarely works cleanly on a mainframe estate. Before you can move a single program, you have to know every reader, writer, alternate index, JCL step, and copybook that shares its data.

## 3. What GitGalaxy Sees in 2.4 Seconds (Without Compiling a Line)

To see how much of this architecture can be recovered automatically—without a mainframe, without Enterprise COBOL, and without running a build—we ran a full-precision `galaxyscope` scan:

```bash
galaxyscope aws-mainframe-modernization-carddemo
```

It finished in **2.37 seconds**, generating all six coordinated outputs—Markdown architecture brief, queryable SQLite knowledge graph, JSON audit manifest, SARIF 2.1.0 (68 findings), CycloneDX SBOM, and 3D topology payload—across **240 of 329 artifacts** (**72.9%** of the repo) and itemizing all **89 excluded files**.

### Scale, Token Mass, and Mainframe Facts

- **58,260 total lines** (**41,272 coding LOC**) across **1,102 functions/paragraphs**
- **593,094 exact tokens** (`tiktoken`)—with `COACTUPC.cbl` alone at **47,957 tokens** (4,237 LOC), followed by `COTRTUPC.cbl` (27,399) and `COTRTLIC.cbl` (23,464).
- **Structured mainframe facts extracted straight to SQLite:** **11,262** COBOL record/field definitions, **1,208** BMS screen fields, **576** JCL job-flow links, **371** dataset references, **134** CSD resource definitions, **107** CICS resource commands, **54** VSAM file-control ops, **39** IMS DBD/PSB gens, **35** DL/I calls, **31** SQL table refs, **22** embedded SQL statements, **22** MQ calls, and **3** `INTRDR` job submissions.
- **Top 5 Structural Pillars (highest inbound connections):** `COCOM01Y.cpy` (21), `COTTL01Y.cpy` (21), `CSDAT01Y.cpy` (21), `CSMSG01Y.cpy` (21), `CSUSR01Y.cpy` (14).
- **Estate compile options:** `estate_options` finds **59 values** in `samples/proc/` (`Enterprise COBOL 6.3`, `CICS`, `NODYNAM`, `RENT`, `NOSEQ`) and explicitly flags **19 estate values / 264 program options** as assumed IBM defaults (`TRUNC(STD)`, `NUMPROC(NOPFD)`, `ARITH(COMPAT)`).

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Series</span><a href="/blog/">All posts in Taking Apart AWS CardDemo</a></div>
  <div><span>Next</span><a href="/blog/carddemo-02-day1-assessment/">02. Day 1 on a Mainframe Estate &rarr;</a></div>
</nav>
