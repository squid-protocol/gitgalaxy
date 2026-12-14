---
title: "05. Translating CardDemo to Java: Deterministic Translation and the L0–L5 Evidence Ladder"
date: 2026-12-14
description: "Separating behavior (deterministic byte-exact Java) from readability (method-by-method LLM refinement under proof), and where all 44 CardDemo programs land on the L0–L5 evidence ladder."
status: draft
series: "Taking Apart AWS CardDemo"
series_order: 5
---

<div class="draft-banner">
<strong>Draft.</strong> These posts are drafts and still changing. Translation and evidence numbers are measured on <a href="https://github.com/aws-samples/aws-mainframe-modernization-carddemo/tree/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"><code>aws-samples/aws-mainframe-modernization-carddemo</code></a> (commit <code>59cc6c2</code>).
</div>

Most COBOL-to-Java tools start with the same pitch: hand a COBOL program to an AI model, ask for clean Java, and hope the tests pass.

In practice, that fuses two very different problems into one gamble: **deciding what the program does** and **deciding how the Java should read**. GitGalaxy flips the order. **Behavior is decided once, deterministically, with no AI model.** Readability comes *after* equivalence is proven—and every step is gated by an automated proof.

## 1. The Three-Stage Pipeline

<p><a href="/blog/media/translation-flow-loop.gif"><img src="/blog/media/translation-flow-loop.gif" alt="Animation of one real run of the CICS to Java pipeline on the CardDemo estate: its kinds of file funnel into the GitGalaxy scan, a blocker report loop counts down the programs still blocked, then verified facts, the Spring Boot project and the Java runtime feed the deterministic Java, which keeps the COBOL as comments, a model rewrites one program into plain Java, and three loops turn: the equivalence harness with its evidence ladder, the rewrite loop and the mutation loop, with what the harness finds looping back to fix the translator and improve the deterministic Java, and with the run's real clock along the bottom"></a></p>
<p class="lede"><strong>CICS to Java Translation Workflow — data from the CardDemo estate.</strong> Every count comes from that run, and the bar is its real clock. <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md#one-estate-cics-to-java">How it is made</a>.</p>

```text
  Original COBOL ──► (1) det_port.py (no LLM) ──► (2) Equivalence Proof (GnuCOBOL + CICS + Db2)
                         Byte-exact Storage/Field      Every scenario + injected faults
                                                                  │
                                                                  ▼ proven
                     (3) Make Readable Under Proof ──► Re-Prove Every Method ──► Human Sign-Off
                         (--style structured --typed   Pass -> Keep              (port_runner review)
                          or det_refine.py, 1 method)  Fail -> Retry / Revert
```

### Stage 1: Faithful by Construction (`det_port.py`, no LLM)
Given the same COBOL source, the deterministic translator emits the exact same Java 17 service every time: `WORKING-STORAGE`, `LINKAGE`, `FD` records, and BMS maps become byte-exact `Storage` arrays (`byte[]`) with `Field` views; COBOL rules (`MOVE`, truncation, padding, overpunch signs) live once in a plain Java 17 runtime (`cobolrt`); paragraphs route through a dispatcher so `GO TO` and `PERFORM ... THRU` work identically; and **any unsupported statement becomes an explicit `throw new Hole("line N: ...")`**—never a guess.

### Stage 2: Prove Equivalence First
Before any model touches a line of Java, the harness runs the original COBOL (GnuCOBOL `-std=ibm -fsign=EBCDIC` + CICS stub + live IBM Db2) alongside the generated Java on the same inputs and injected faults.

### Stage 3: Make It Readable *Under Proof*
1. **Deterministic cleanup (`--style structured --typed`):** Cuts batch runtime calls by **36%** with zero LLM involvement.
2. **Method-by-method LLM refinement (`det_refine.py`):** Hands **one paragraph method at a time** to a model for Javadoc, named 88-level predicates, and helper extraction. After every method, the harness re-proves; if behavior changed, it retries once with the diff or reverts.

### Case Study: Refactoring `COACTUPC` Under Proof
CardDemo's heaviest program ([`app/cbl/COACTUPC.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COACTUPC.cbl): **4,236 lines, 66 `GO TO`s, 109 paragraph methods**) translated **1,415/1,415 statements with 0 holes**. Then `det_refine.py` refined all **109 methods** one by one: **109 kept** (98 first-try, 11 on retry, **0 reverted**), cutting `Cobol.*` runtime calls from **3,614 to 1,347 (−63%)**. When **83 held-out per-field scenarios** were added later, the refined port passed all **137 scenarios (405 of 405 events equal)** unchanged.

## 2. The L0–L5 Evidence Ladder

> **Honest disclosure:** CardDemo is a **burned estate** for us—we developed the translator and harness against it. These numbers measure how far the pipeline reaches on a development estate, not a blind benchmark.

| Level | Name | CardDemo Programs | Notable Programs |
|---|---|---:|---|
| **L4** | **Branch coverage** *(100% para + net branch)* | **11** | `COSGN00C`, `COADM01C`, `COBIL00C`, `COCRDSLC`, `COTRN00C`–`02C`, `COUSR00C`–`03C` |
| **L3** | **Paragraph coverage** *(100% live para)* | **3** | `COCRDLIC` (45 scenarios, 99.3% net branches), `COMEN01C` (96.7%), `CORPT00C` (98.1%) |
| **L2** | **Executed equivalent** *(all scenarios equal)* | **12** | `COACTUPC` (137 scenarios), `COACTVWC` (20), `COTRTUPC` (34 Db2), plus 9 batch programs |
| **L1** | **Translated whole** *(0 holes)* | **4** | `COBTUPDT`, `CBEXPORT`, `CBIMPORT`, `COCRDUPC` *(held at L1 by the CVV-spaces quirk from Post 4)* |
| **L0** | **Inventoried** *(holes or refused)* | **14** | 6 IMS DB, 3 MQ missing vendor copybooks, 3 control-block/Assembler, 2 single-hole near-misses |
| **L5** | **Mutants accounted for** | **0** | Pipeline wired; estate-wide measurement next |

**Totals across 44 programs:** **30 translated whole**, **26 at L2+**, **14 at L3+**, **11 at L4**, **0 stale**.

## 3. What the Evidence Report Explicitly Does *Not* Prove

Every evidence report prints six migration dimensions as **unmeasured**: **data migration**, **JCL streams**, **external interfaces**, **performance**, **security (RACF/CICS)**, and **cutover**. Every verdict is scoped precisely to GnuCOBOL + our CICS stub + live Db2 for Linux under a published oracle-assumptions register—never a blanket claim about IBM z/OS.

<nav class="series-nav" aria-label="Series navigation">
  <div><span>Previous</span><a href="/blog/carddemo-04-quirks-and-bugs/">&larr; 04. 12 Quirks and Edge-Case Bugs</a></div>
  <div><span>Next</span><a href="/blog/carddemo-06-proving-equivalence/">06. Proving Equivalence Without a Mainframe &rarr;</a></div>
</nav>
