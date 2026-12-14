---
title: "02. Day 1 on a Mainframe Estate: What a Modernization Team Wants to Know First"
date: 2026-12-14
description: "The six scoping questions a modernization lead asks in Week 1—and how a single 2.4-second zero-compile GitGalaxy scan of CardDemo answers them."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 2
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. All metrics come from a single 2.4-second, zero-compile full-precision GitGalaxy scan of <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>).
</div>

When a modernization team inherits a mainframe repository on Day 1, they are not trying to rewrite COBOL yet. They are trying to answer six scoping questions before anyone commits a budget, promises a timeline, or picks a first migration wave:

1. **What do we actually have—and what is missing from the repo?**
2. **How big is it (for humans and for AI tools)?**
3. **Where are the blast-radius hubs?**
4. **Which programs are the hardest or most fragile to touch?**
5. **What compiler and runtime facts are stated versus assumed?**
6. **How do we slice this into migration waves?**

With one command—`galaxyscope <repo>`—GitGalaxy builds a queryable SQLite knowledge graph, an architecture brief, a SARIF security report, a CycloneDX SBOM, and a 3D topology map in **2.37 seconds**, with no mainframe compiler required. Here is what a modernization lead learns about AWS CardDemo in the first five minutes.

## 1. "What Do We Actually Have—and What's Missing?"

Before estimating effort, you need an honest inventory of both what was scanned and what was skipped:

- **329 tracked artifacts** total: **240 scanned** (72.9%) across **9 languages** (COBOL, JCL, BMS, HLASM, Db2 SQL, CICS CSD, Shell, Markdown, Plaintext) and **89 excluded**—every exclusion itemized by extension and reason (12 EBCDIC `.ps` data files, 11 `.png` screenshots, 8 `.ctl` load cards, 50 extensionless marker/data files, 2 `.zip`, `.drawio`, `.ca7`, `.controlm`, `.awk`).
- **Four distinct subsystems** visible immediately from the directory and fact tables: Core CICS/VSAM/Batch, optional Db2 (`31` SQL table refs, `22` embedded SQL statements), optional IMS/Db2/MQ (`39` IMS DBD/PSB gens, `35` DL/I calls, `22` MQ calls), and optional VSAM/MQ.
- **Missing vendor libraries surfaced on Day 1:** The translator immediately flags that `COPAUA0C`, `COACCT01`, and `CODATE01` depend on IBM MQ system copybooks (`CMQODV`, `CMQGMOV`) that are **not in the repository**. Instead of discovering missing `SYSLIB` dependencies three months into a sprint, you have an exact shopping list for the mainframe sysprog on Day 1.

## 2. "How Big Is It—for Humans and for AI?"

Line counts alone lie on mainframes because of comment headers, copybooks, and 3270 map boilerplate. GitGalaxy separates total lines, coding lines, structural units, and exact `tiktoken` token mass:

| Dimension | CardDemo Measurement | Why a Lead Cares |
|---|---:|---|
| **Total lines / Coding LOC** | 58,260 / 41,272 | Separates real logic from comment blocks and JCL/data padding |
| **Functions / Paragraphs** | 1,102 | True unit count of behavioral blocks to test and review |
| **COBOL Record/Field Defs** | 11,262 | Size of the data-layout surface (copybooks + working storage) |
| **BMS 3270 Screen Fields** | 1,208 | Size of the UI migration surface across 21 screens |
| **JCL Job-Flow Links / Datasets** | 576 / 371 | Size of the batch orchestration surface |
| **Exact Token Mass (`tiktoken`)** | **593,094 tokens** | Too large to fit in a single 200K LLM context window—even for a "small" sample app |

And token mass is heavily skewed: **one file (`COACTUPC.cbl`) accounts for 47,957 tokens** (over 8% of the entire repo), followed by `COTRTUPC.cbl` (27,399) and `COTRTLIC.cbl` (23,464). A uniform "per-program" estimate will badly underprice the top five screens.

## 3. "Where Are the Blast-Radius Hubs?"

The import and copybook graph tells you which files you cannot safely change in isolation:

- **Graph shape:** `0.0%` cyclic density (a clean DAG), modularity `0.4681`, average path length `1.33`, and **47 articulation points**.
- **Top 5 Structural Pillars (highest inbound connections):** [`COCOM01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COCOM01Y.cpy) (21 inbound), `COTTL01Y.cpy` (21), `CSDAT01Y.cpy` (21), `CSMSG01Y.cpy` (21), `CSUSR01Y.cpy` (14).
- **Cross-subsystem data pillar:** [`CVACT01Y.cpy`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/CVACT01Y.cpy) (300-byte account record) is imported by **14 programs across all four subsystems** (online, batch, IMS/MQ, VSAM/MQ).

**Day-1 takeaway:** Freeze the copybook contract early. Any team modernizing a single screen in isolation has to treat `COCOM01Y` and `CVACT01Y` as shared API contracts.

## 4. "Which Programs Are the Hardest to Touch?"

GitGalaxy's Structural Surface Profile and magnitude rankings point straight at the outliers before anyone reads a single file:

- **Heaviest control-flow & mutation concentration:** `COACTUPC.cbl` (4,237 LOC, 403 branches, 700 state mutations, 18 outbound dependencies; top paragraphs `1100-RECEIVE-MAP` at 387 LOC and `3300-SETUP-SCREEN-ATTRS` at 451 LOC), followed by `COTRTLIC.cbl` (2,099 LOC, 216 branches) and `COCRDUPC.cbl` (1,561 LOC, 170 branches).
- **Highest I/O surface:** `CBSTM03A.CBL` (97 I/O signals)—which also hides z/OS control-block pointer chains (`PSA`/`TCB`/`TIOT`) and `ALTER` statements.
- **Highest debt/low-level markers:** `app/asm/MVSWAIT.asm` (81.8%) and `app/asm/COBDATFT.asm` (68.5%)—the two raw Assembler routines.
- **Dead-code candidates to verify:** Unreferenced paragraphs flagged in `COCRDLIC` (`SEND-PLAIN-TEXT`, `SEND-LONG-TEXT`), `COCRDSLC` (`9150-GETCARD-BYACCT`, `SEND-LONG-TEXT`), and `COACTUPC` (`1230-EDIT-ALPHANUM-REQD`, `1240-EDIT-ALPHANUM-OPT`).
- **Security / SAST triage:** 68 SARIF findings exported, including a rule-based Credential Material flag on `PAUDBLOD.CBL` (97.5%) and `COTRTUPC.cbl` (19.0%) for quick human review.

## 5. "What Runtime & Compiler Facts Are Stated vs. Assumed?"

Two COBOL compilers—or the same compiler with `TRUNC(STD)` vs. `TRUNC(OPT)`—can produce different numbers from the exact same source code. On Day 1, GitGalaxy's `estate_options` resolver reads CardDemo's compile PROCs (`samples/proc/BUILDBAT.prc`, `BUILDONL.prc`) and hands the team a two-column checklist:

- **Confirmed from the repo (59 values):** `Enterprise COBOL 6.3`, `CICS`, `NODYNAM`, `RENT`, `NOSEQ`, plus per-program overrides on 11 programs.
- **Assumed IBM defaults (19 estate values; 264 result-changing program options):** `TRUNC(STD)`, `NUMPROC(NOPFD)`, `ARITH(COMPAT)`, `CODEPAGE(1140)`, `INTDATE(ANSI)`, `NOSSRANGE`, `ZONEDATA(PFD)`.

That second list becomes an immediate questionnaire for the mainframe operations team: *"Confirm these 10 installation defaults on your production LPAR before we lock the target runtime."*

## 6. "How Do We Slice This Into Migration Waves?"

Putting the scan graph, blocker report, and complexity rankings together produces a defensible Day-1 wave plan:

```text
  ┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
  │ Wave 1: Core CICS/Batch  │    │ Wave 2: Heavy UI & Db2   │    │ Wave 3: Arch. Edges      │
  │ ~20 programs | 0 holes   │───►│ ~10 programs | High load │───►│ 14 L0 programs           │
  │ Sign-on, Menus, Users,   │    │ COACTUPC (4.2K LOC),     │    │ 6 IMS DB, 3 MQ (missing  │
  │ Bill Pay, Trans, Batch   │    │ COACTVWC, COCRDLIC/UPC,  │    │ SYSLIB), 3 Control-Block │
  │                          │    │ Db2 Tran Types           │    │ & HLASM, 2 near-misses   │
  └──────────────────────────┘    └──────────────────────────┘    └──────────────────────────┘
```

## 7. What a Day-1 Scan *Cannot* Tell You

An honest assessment is just as clear about its blind spots. A static repository scan cannot measure production data quality, runtime volumes and batch-window SLAs, RACF policies outside the repo, or whether the existing COBOL itself has latent bugs. What it *does* give you—in under three seconds, without touching a mainframe—is a verified map of the territory, a ranked risk list, a missing-artifact checklist, and a realistic wave plan grounded in the actual code.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-01-teardown/">&larr; 01. CardDemo Teardown</a></div>
  <div><span>Next</span><a href="/blog/carddemo-03-mapping-dependencies/">03. Mapping Mainframe Dependencies by Example &rarr;</a></div>
</nav>
