<div align="center">

# CICS to Java

[GitGalaxy](../../../README.md) / [gitgalaxy](../../README.md) / [tools](../README.md) / **cobol_to_java**

This folder holds the CICS and COBOL to Java translator, its Java runtime, and the Spring Boot project generators.

`gitgalaxy cobol to-java` reads a mainframe estate and generates a Spring Boot skeleton from facts the engine verified.
`port_runner run` takes a required `--backend` and has no default. `det` is the rule-based translator and uses
no model. `openai`, `anthropic` and `command` are model backends, used only when named. The harness checks each
ported program against the original COBOL and reports an evidence level (`L0` to `L5`). The comparison is byte
for byte, in ASCII on Linux, with the COBOL compiled by GnuCOBOL. A statement the translator cannot handle becomes
a named `Hole` or a refusal that cites the IBM manual. Every port ships with its evidence record, and a person
approves every port.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif" alt="Animation of one real run of the CICS to Java pipeline on the CardDemo estate: its kinds of file funnel into the GitGalaxy scan, a blocker report loop counts down the programs still blocked, then verified facts, the Spring Boot project and the Java runtime feed the deterministic Java, which keeps the COBOL as comments, a model rewrites one program into plain Java, and three loops turn: the equivalence harness with its evidence ladder, the rewrite loop and the mutation loop, with what the harness finds looping back to fix the translator and improve the deterministic Java, and with the run's real clock along the bottom"></a></p>
<sub><strong>CICS to Java Translation Workflow - data from one estate.</strong> Every count comes from one real run, and the bar is its real clock. The model rewrite is a recorded run from the levels-of-help experiment. The blocker-report, translator-fix, rewrite and mutation loops are off that clock, and their days are <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/loop_time_estimates.md">estimates</a>. How it is made: <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md#one-estate-cics-to-java">docs/media</a>.</sub>

[![CICS to Java: where we stand](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_status/progress.svg)](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md)

**Current numbers** (the evidence ladder, the CICS commands modeled, the mutation kill rate, the crucibles and the
era table) are generated from the repo's own artifacts, each with its source and the commit it was rendered from, on
the [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md) (#5280). This README states no status counts. Levels are evidence levels,
and the oracle is GnuCOBOL plus IBM documentation, not z/OS.

Targets: Java 17 and 21, Maven and Gradle, five databases
([target matrix](#choosing-the-java-you-get-the-target-config); compiling is not equivalence).

<a href="#quickstart"><strong>Quickstart</strong></a> ·
<a href="#pick-your-front-door"><strong>Front door</strong></a> ·
<a href="#what-you-ask-what-you-get"><strong>Ask / get</strong></a> ·
<a href="#the-pipeline"><strong>Pipeline</strong></a> ·
<a href="#coverage-across-cics-eras"><strong>CICS eras</strong></a> ·
<a href="#one-cics-command-spec-both-runtimes"><strong>CICS spec</strong></a> ·
<a href="#evidence-ladders-and-where-it-stands"><strong>Evidence</strong></a> ·
<a href="#what-the-harness-adds-when-a-model-writes-the-java"><strong>Models + harness</strong></a> ·
<a href="#where-the-journey-stands"><strong>Journey</strong></a> ·
<a href="#the-forges"><strong>Forges</strong></a> ·
<a href="#choosing-the-java-you-get-the-target-config"><strong>Target config</strong></a> ·
<a href="#limits"><strong>Limits</strong></a>

</div>

---

<a id="quickstart"></a>

## Quickstart

```sh
# 0. Assess an estate offline (read-only, zero customer source text in the report)
gitgalaxy assess /path/to/estate --out readiness.json

# 1. Extract verified facts and generate the clean-room staging directory
gitgalaxy cobol refractor /path/to/estate --scan

# 2. Generate the Spring Boot project, migration worklist, and porting tickets
gitgalaxy cobol to-java <staging-dir> [--config modernize.yaml]

# 3. Port a program (--backend is required: det uses fixed rules and no model; openai, anthropic and command are model backends)
python -m gitgalaxy.tools.cobol_to_java.port_runner run <project> \
    --ticket COBIL00C --backend det --source-root /path/to/estate --style structured --typed

# 4. Check the port against the COBOL under GnuCOBOL + CICS/Db2/LE models (normal + injected faults)
python -m gitgalaxy.tools.cobol_to_java.port_runner prove <project> --ticket COBIL00C

# 5. A person reviews the evidence record and approves or rejects
python -m gitgalaxy.tools.cobol_to_java.port_runner review <project> --ticket COBIL00C
```

The `det` path runs locally and calls no model. `gitgalaxy assess` ([`gitgalaxy/tools/readiness/`](../readiness/README.md)) runs under an offline socket guard and writes a schema-validated readiness report with no source text in it.

---

<a id="pick-your-front-door"></a>

## Pick your front door

| If you want to... | Start here |
|---|---|
| **Check how ready an estate is** without exfiltrating source code | [Offline readiness assessment (`gitgalaxy assess`) ↓](#what-you-ask-what-you-get) and [Coverage across CICS eras ↓](#coverage-across-cics-eras) |
| **Audit an existing COBOL to Java port** for paragraph-level structural fidelity | [`translation_fidelity.py`](../../../tests/tools/translation_fidelity.py) and [What you ask, what you get ↓](#what-you-ask-what-you-get) |
| **Book a free consultation & blocker-report walkthrough** | [What you ask, what you get ↓](#what-you-ask-what-you-get) (`gitgalaxy assess --redact` + GitGalaxy estate report) |
| **Translate COBOL and CICS deterministically** with no LLM in the loop | [The pipeline ↓](#the-pipeline) and [Deterministic translation (`det/`) ↓](#deterministic-translation-det-and-cobolrt) |
| **Refactor a checked port for readability** with a model (opt-in), gated on the equivalence check | [Step 3: Port and refine ↓](#the-pipeline) and [`det_port_design.md`](../../../docs/language_status/det_port_design.md) |
| **See which CICS commands, BMS maps, Db2 SQL, and macro tables work** | [One CICS command spec, both runtimes ↓](#one-cics-command-spec-both-runtimes) |
| **Audit the evidence and mutation numbers** on the public estates | [Evidence ladders and where it stands ↓](#evidence-ladders-and-where-it-stands) |
| **Customize the generated Spring Boot stack** (Java 17/21, Gradle/Maven, DBs) | [Choosing the Java you get ↓](#choosing-the-java-you-get-the-target-config) |
| **Understand what the oracle does not show** | [Limits ↓](#limits) and the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md) |

---

<a id="what-you-ask-what-you-get"></a>

## What you ask, what you get

| You ask | `gitgalaxy cobol to-java` gives you |
|---|---|
| *How much of our estate will translate today, and what blocks the rest?* | `gitgalaxy assess` tags every program by its [CICS era](#coverage-across-cics-eras), counts whole translations vs. holes, and ranks the exact gap rules to land first ([`readiness/`](../readiness/README.md)). |
| *Can we share a blocker report without leaking proprietary names or literals?* | `gitgalaxy assess --redact` (and the blocker report tool, `#5054`) emits keyed-hash labels verified by a zero-leakage schema check. |
| *How do you translate business logic without a model?* | [`det/`](det/) lowers each COBOL and `EXEC CICS` statement into calls against [`cobolrt`](det/cobolrt/), a pure Java 17 runtime that preserves byte storage, `REDEFINES`, zoned/COMP-3 signs, EBCDIC collation, and `PERFORM THRU` control flow ([design](../../../docs/language_status/det_port_design.md)). |
| *What happens when a program hits an unsupported CICS option or verb?* | The CICS spec ([`gitgalaxy/standards/cics/`](../../standards/cics/README.md)) refuses it by name with an IBM manual citation, or emits an explicit `throw new Hole(...)` counted in the report. Nothing is silently stubbed. |
| *How do you know the Java behaves like the COBOL?* | [`equivalence.py`](../../../tests/tools/equivalence.py) runs the COBOL under GnuCOBOL and the Java on the JVM across normal and fault-injected scenarios, comparing every output file, `DISPLAY`, BMS screen, `COMMAREA`, container, queue, and Db2 table row ([what is compared](#the-pipeline)). |
| *What about CICS system macro tables (`DFHSIT`, `DFHPCT`, `DFHFCT`, ...)?* | Macro table parsers extract CSD and assembler macro definitions (`DFHSIT`, `DFHPCT`, `DFHPPT`, `DFHFCT`, `DFHDCT`) into structured resource metadata and refuse obsolete telecommunication macros (`DFHTCT TYPE=LINE/SDSCI`, `DFHMCT TYPE=RECORD`) with IBM citations (`#5120`, `#5154`). |
| *What if we want idiomatic Java instead of byte-array runtime calls?* | `--style structured --typed` promotes fields to native Java types where safe, and `port_runner refine --min-fidelity` lets your model rewrite one method at a time. A rewrite is kept only if the equivalence check and the paragraph structural fidelity check both still pass. |
| *Can we audit an existing COBOL to Java port to see what was faithfully translated?* | [`translation_fidelity.py`](../../../tests/tools/translation_fidelity.py) pairs COBOL paragraphs with Java methods (via `traceability.json`, `/** <PARAGRAPH>. */`, or normalized names) and scores branch, call, size, and data-ref preservation against shuffled and unrelated null controls. |
| *Can we get a free consultation and GitGalaxy report to gauge effort before committing?* | Run `gitgalaxy assess --redact` locally (no source text leaves the machine) to produce a redacted blocker report and GitGalaxy architectural inventory, then reach out (`joe@gitgalaxy.io`) for a free walkthrough of what you have and what is needed to get migration-ready. |
| *Has it been tried on an estate it was not built against?* | Once. The first registered blind trial ([`blind1_proof_run.md`](../../../docs/language_status/blind1_proof_run.md), #8073) ran `det` alone, with no model, on IBM's public `example-health-apis` sample, drawn blind. No program translated whole at first contact. The trial record and the [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md) give the first-try rates for both harness runs. That estate is now a development estate ([`estate_health_apis.md`](../../../docs/language_status/estate_health_apis.md)). |

---

<a id="the-pipeline"></a>

## The pipeline

1. **Facts (`gitgalaxy cobol refractor --scan`).** Stages the estate and records what the engine verified per
   program: record layouts (copybooks, `REDEFINES`, `OCCURS`, `88`-level conditions), datasets and JCL
   steps, CICS commands and `COMMAREA`s, channels and containers, `CALL` / `LINK` / `XCTL` targets,
   Db2 tables, BMS maps, and CICS macro tables. The extraction tools live in
   [`../cobol_to_cobol/`](../cobol_to_cobol/README.md).
2. **Skeleton (`gitgalaxy cobol to-java`).** Builds the Spring Boot project from those facts, one forge per
   kind of fact ([The forges ↓](#the-forges)), and writes a line-by-line provenance manifest
   (`traceability.json`). Where a fact is missing, or two facts disagree, it writes an item in
   the migration worklist (`migration_worklist.md`). It never guesses. Each program with business
   logic gets a porting ticket (`ai_agent_jobs/<PROGRAM>_port_ticket.md`).
3. **Port (`port_runner run` / `refine` / `submit`).** `run` sends a ticket to the backend named by `--backend`, which is required and has no default:
   - **The deterministic translator** (`--backend det --source-root ESTATE [--style structured] [--no-typed] [--no-groups]`) uses
     no model. Typed state, group items included, is its default. It translates the statements the burned estates use into calls against `cobolrt`. It records which
     paragraph each method came from (`/** <PARAGRAPH>. */` Javadoc, `translation.paragraph_methods` in the event log).
     It never inlines or drops a paragraph, in `dispatch` or `structured` style, and a `*-EXIT` stub keeps its method
     (`tests/cobol_mainframe/test_det_paragraph_provenance_8488.py`). A merged method in a downstream port comes from
     a model rewrite or a hand port, and `refine --min-fidelity` guards the former.
   - **Model-assisted readability refinement** (`port_runner refine [--min-fidelity ...]`, opt-in) accepts only the
     model backends (`openai`, `anthropic`, `command`). It rewrites a det port that passed its check, one method at a time. It enforces `structural_fidelity_guard` (Javadoc
     provenance and branch structure kept) and reruns the equivalence check after each method. A rewrite that
     changes behavior or structural fidelity is reverted.
   - **A model the customer names** (`--backend openai`, `anthropic` or `command`) **or a person** (`submit`) ([the porting loop](../../../docs/language_status/porting_loop.md)):
     checked by [`cobol_to_java_guardrail.py`](cobol_to_java_guardrail.py) against the generated
     project's inventory so it cannot invent endpoints, repositories, or unverified record fields,
     or compare a String field with `compareTo` / `equals` instead of `CobolCompare` (`collation`, #4035).
4. **Check (`port_runner prove [--source-root ESTATE]`).** Runs the equivalence harness
   ([`tests/tools/equivalence.py`](../../../tests/tools/equivalence.py)): the COBOL under GnuCOBOL
   and the port on the JVM, with identical inputs, both in ASCII on Linux. When `--source-root` is supplied, `prove` also
   records a per-paragraph structural `fidelity` stamp and review `outliers` checklist in the event log. What must match byte for byte, per case kind:
   - **Batch:** every output record, field by field; `RETURN-CODE` or abend; every `DISPLAY` line
     (`SYSOUT`, formatted as IBM COBOL writes it).
   - **CICS:** every task event in order, including each `SEND MAP` (text, attribute bytes, extended color,
     highlight, cursor position, and options), `SEND TEXT`, `RECEIVE MAP`, `CONVERSE`, TS/TD queue
     writes, channel/container contents (including CCSID conversions), named counters, `POST`/`WAIT`,
     `RETURN` or `XCTL` with its `COMMAREA` or channel, and abend codes.
   - **CALL / LINK:** every `USING` item after each `CALL`, `RETURN-CODE`, `LINK`ed `COMMAREA` or
     channel mutations, and multi-program tasks ported and checked together.
   - **Db2:** every compared table, row by row, after each run and after `SYNCPOINT` / `SYNCPOINT ROLLBACK`
     or abend backout, with both sides running SQL against a real IBM Db2 Community Edition container
     ([`tests/tools/equivalence_db2.py`](../../../tests/tools/equivalence_db2.py)).
   - **Fault plans:** file statuses and CICS conditions (`NOTFND`, `DUPKEY`, `INVREQ`, `LENGERR`,
     `ENDFILE`, `ENQBUSY`, `PGMIDERR`, ...) injected on both sides at the same statement.
5. **Review (`port_runner review`).** A person inspects the evidence record and approves or rejects
   each port. No tool marks a port approved.

---

<a id="deterministic-translation-det-and-cobolrt"></a>

## Deterministic translation (`det/` and `cobolrt`)

The deterministic translator ([`gitgalaxy/tools/cobol_to_java/det/`](det/)) compiles COBOL + CICS +
embedded SQL into a Spring service without calling an LLM ([full design and runtime contract](../../../docs/language_status/det_port_design.md)):

| Module | Role |
|---|---|
| [`det/program.py`](det/program.py), [`det/gen.py`](det/gen.py) | Parses program structure, computes `WORKING-STORAGE` / `LINKAGE` / `FD` / BMS map initial byte images (`Storage.image`), drops unused `Field` views, and emits the Java class |
| [`det/batch_files.py`](det/batch_files.py), [`det/sibling_calls.py`](det/sibling_calls.py) | Families split out of `det/program.py` (#7444), each taking its part of `_translate` with it: FILE-CONTROL / FD entries and the DetFiles handle each file is bound to (`file_handles`); CALLs of sibling programs, their USING contract, LE condition-handler entries and every CALLed service's wiring (`wire_callees`). `program.py` imports every name back |
| [`det/layout.py`](det/layout.py), [`det/expr.py`](det/expr.py), [`det/stmt.py`](det/stmt.py) | Exact byte offsets, `REDEFINES` overlays, `OCCURS DEPENDING ON`, `88`-level condition methods, arithmetic, `MOVE`, `STRING`/`UNSTRING`/`INSPECT`, and `PERFORM THRU` dispatch |
| [`det/cics.py`](det/cics.py), [`det/cvda.py`](det/cvda.py) | Lowers `EXEC CICS` commands, `HANDLE CONDITION / AID / ABEND` tables, `RESP`/`RESP2`, BMS map marshalling, channels/containers, files, queues, counters, web/document APIs, and `SYNCPOINT` |
| `det/cics_*.py` (`cics_common`, `cics_conditions`, `cics_containers`, `cics_counters`, `cics_faults`, `cics_filecontrol`, `cics_program`, `cics_queues`, `cics_storage`, `cics_system`, `cics_taskcontrol`, `cics_terminal`, `cics_web`) | The command families split out of `det/cics.py` (#5274) and their shared helpers (`cics_common.py`, #7153); `Cics` inherits them and dispatches through `COMMAND_FAMILIES` |
| [`det/source.py`](det/source.py), [`det/replace.py`](det/replace.py), [`det/engine_layout.py`](det/engine_layout.py), [`det/entity.py`](det/entity.py) | The program as the translator reads it (COPY expanded with REPLACING, then the REPLACE statement applied (#8412), continuations joined, origins kept); record layouts taken from the engine (`GalaxyIR.record_layout`, #5649); a generated entity's id from a record's key bytes |
| [`det/idcams.py`](det/idcams.py), [`det/tso.py`](det/tso.py), [`det/ims_region.py`](det/ims_region.py) | JCL steps the translator reads as programs: IDCAMS `REPRO` as a record copy (#4268), the program an `IKJEFT01` step runs, and the IMS region a `DFSRRC00` `PARM` starts (#4890) |
| [`det/bll.py`](det/bll.py), [`det/osvs.py`](det/osvs.py) | OS/VS COBOL `BLL` cell pointer aliasing, chained BLL cells, `SET cell TO NULL` on `MOVE ZERO / LOW-VALUES`, and `LANGLVL(1)` / `CMPR2` rules |
| [`det/sql.py`](det/sql.py), [`det/dyncall.py`](det/dyncall.py), [`det/hfp.py`](det/hfp.py) | Embedded `EXEC SQL` (`SELECT`, cursors, host variables, `SQLCODE`), dynamic `CALL` resolution, and hexadecimal floating-point (`HFP`) rules |
| [`det/dli.py`](det/dli.py), [`det/mq.py`](det/mq.py) | IMS DL/I: batch `CALL 'CBLTDLI'` under `ENTRY 'DLITCBL'` and, under CICS, `EXEC DLI` (`#4893`); IBM MQ: `MQOPEN`/`MQGET`/`MQPUT`/`MQPUT1`/`MQCLOSE` from a CICS program (`#4892`). Each runs on a modeled runtime with a COBOL-side twin; anything else is a named hole |
| [`det/dfsort.py`](det/dfsort.py) | DFSORT step cards (`SORT FIELDS`, `OUTREC FIELDS`/`BUILD`) lowered to a COBOL `SORT` program and checked like any other (`#4268`) |
| [`det/hlasm.py`](det/hlasm.py) | Command-level CICS assembler (`DFHEIENT`) lowered to a COBOL program inside a named subset, then translated like COBOL; outside the subset the program is refused whole, by name ([design](../../../docs/language_status/hlasm_cics_design.md), `#5859`) |
| [`det/refine.py`](det/refine.py) | Method-by-method LLM readability refactoring (opt-in), gated on the equivalence check |
| [`det/cobolrt/`](det/cobolrt/) | Plain Java 17 runtime (`Storage`, `Field`, `Cobol`, `DetCics`, `CicsSpec`, `CobolSql`, `PerformDispatcher`) with zero Spring dependency |

---

<a id="coverage-across-cics-eras"></a>

## Coverage across CICS eras

Real mainframe estates are layered across five decades of IBM compilers and CICS releases. The
readiness scanner ([`gitgalaxy/tools/readiness/era_tags.py`](../readiness/era_tags.py)) tags every
program and copybook by the concrete constructs ("tells") it uses, never by file dates, and detects
**mixed-era** programs (such as a 1980s `HANDLE CONDITION` / `BLL` program with a 2010s `PUT CONTAINER`
call bolted on).

| Era | IBM stack and period | Source tells detected (`era_tags.py`) | Burned-estate status | What works today, and named refusals |
|---|---|---|---|---|
| **Era 0** | **CICS Macro Level** *(Pre-CICS/ESA 3.2)* | `DFHxx TYPE=` macro calls (`dfh-macro-call`), `DFHCSADS` / `DFHTCADS` (`csa-tca-dsect`) | **Application code refused by design** (`#5121`); **macro tables parsed** (`#5120`, `#5154`) | Macro-level application code is refused up front. Command-level assembler (`DFHEIENT`) translates through the HLASM lowering when it stays inside its subset (`#5859`, the zECS programs); other assembler is refused by name. System macro tables (`DFHSIT`, `DFHPCT`, `DFHPPT`, `DFHFCT`, `DFHDCT`) are extracted; obsolete `DFHTCT LINE/SDSCI` & `DFHMCT RECORD` are refused with IBM cites. |
| **Era 1** | **Command Level + OS/VS COBOL** | `BLL` cells (`bll-cells`), `SERVICE RELOAD`, `HANDLE CONDITION / AID / ABEND`, `CALL 'CBLTDLI'` / `EXEC DLI`, `LANGLVL(1)` | HANDLE + BLL programs and the IMS DL/I programs (`#4893`); level counts on the progress page | `HANDLE CONDITION/AID/ABEND`, `PUSH/POP HANDLE`, and chained `BLL` cells (`#5119`) reach L3/L4. IMS DL/I (`CBLTDLI`, `EXEC DLI`, `ENTRY 'DLITCBL'`) translates on a modeled runtime (`#4893`, `#5233`). |
| **Era 2** | **COBOL II / COBOL 85 + CICS/MVS & Db2** | `RESP` / `RESP2`, `EXEC SQL`, `ADDRESS OF`, `SET ADDRESS`, `LINK SYSID` (DPL), `CMPR2`, `LANGLVL(2)` | Level counts on the progress page (Eras table) | Full VSAM file control (including `UPDATE TOKEN` and `RESP2`), BMS 3270 maps, `LINK`/`XCTL`/`RETURN`, TS/TD queues (`SET/INQUIRE TDQUEUE`), `GETMAIN`/`FREEMAIN` + `SET ADDRESS OF`, `ENQ`/`DEQ`, `START`/`RETRIEVE`, `POST`/`WAIT`, and live Db2 `EXEC SQL`. |
| **Era 3** | **LE / COBOL for OS/390 + IBM MQ** | `CALL 'CEExxxx'` (`le-callable`), `CALL 'MQOPEN/GET/PUT...'` (`mq-call`), `EXCI` (`DFHXCIS`), 3270 Bridge (`DFHBR*`) | LE-callable programs and the MQ programs (`#4892`); level counts on the progress page | LE date/time and abend services (`CEEDAYS`, `CEELOCT`, `CEE3ABD`) are modeled; custom condition handlers (`CEEHDLR`/`CEEHDLU`) are refused, and so are the services a handler calls (`CEEMGET`, `CEESGL`, `CEENCOD`, `CEEMRCE`, `CEE3SRP`); the handler program's `SET ADDRESS OF ... TO token` is the `pointers` refusal (#5042) and its `SET RESUME TO TRUE` translates. The core MQI queue calls from CICS programs translate on a modeled runtime (`#4892`). |
| **Era 4** | **Enterprise COBOL + Modern CICS TS** | `PUT/GET CONTAINER` & `CHANNEL`, `EXEC CICS WEB` / `SOAPFAULT`, `RUN TRANSID` / `FETCH` (`async`), `COUNTER` / `DCOUNTER`, `JSON/XML PARSE`, `ARITH(EXTEND)` | Level counts on the progress page (Eras table) | Channels & containers (including `FROMCCSID` / `INTOCCSID` / `CONVERTST` code-page conversion, `#4270`), async `RUN TRANSID`/`FETCH CHILD`, named counters (`COUNTER`/`DCOUNTER` + `REWIND`/`WRAP`), `WEB` HTTP and `DOCUMENT CREATE/RETRIEVE` are modeled. `SOAPFAULT CREATE` and `ARITH(EXTEND)` float exponentiation are open gap rules. |

---

<a id="one-cics-command-spec-both-runtimes"></a>

## One CICS command spec, both runtimes

Every `EXEC CICS` command is governed by a single declarative specification in
[`gitgalaxy/standards/cics/`](../../standards/cics/README.md) ([design](../../../docs/language_status/cics_command_spec.md),
[live status](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/cics_spec_status.md)).
From that one source, the build generates both the Java runtime tables
([`CicsSpec.java`](CicsSpec.java)) and the C header for the GnuCOBOL CICS stub
(`tests/equivalence/cics/ggcics_spec.h`), so the Java port and the COBOL oracle cannot drift on
`DFHRESP` codes, `EIBFN` bytes, abend codes, or refused options.

The spec tracks every CICS command by name. The counts are on the [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md).
- **Full commands** modeled in both the deterministic translator and the CICS stub runtime:
  - **File control (VSAM):** `READ`, `WRITE`, `REWRITE`, `DELETE`, `UNLOCK`, `STARTBR`, `READNEXT`, `READPREV`, `ENDBR`, `RESETBR` (including `GENERIC`, `KEYLENGTH`, `UPDATE TOKEN`, `RBA`/`RRN`, and exact `NOTFND` / `DUPKEY` / `INVREQ` / `LENGERR` `RESP2` semantics).
  - **Terminal & BMS 3270:** `SEND MAP`, `RECEIVE MAP`, `SEND TEXT`, `SEND CONTROL`, `SEND`, `RECEIVE`, `CONVERSE`, `ISSUE ERASEAUP`.
  - **Program, task & storage control:** `LINK`, `XCTL`, `RETURN`, `LOAD`, `RELEASE`, `ABEND`, `SYNCPOINT`, `SYNCPOINT ROLLBACK`, `GETMAIN`, `FREEMAIN`, `ASSIGN`, `ADDRESS`, `ADDRESS SET`, `ENQ`, `DEQ`, `ENTER TRACENUM`, `SUSPEND`.
  - **Channels & containers:** `PUT CONTAINER`, `GET CONTAINER`, `MOVE CONTAINER`, `DELETE CONTAINER`, `STARTBROWSE CONTAINER`, `GETNEXT CONTAINER`, `ENDBROWSE CONTAINER`, `DELETE CHANNEL`, `QUERY CHANNEL` (with `BIT`/`CHAR` mode and `FROMCCSID`/`INTOCCSID`/`CONVERTST` code-page conversion).
  - **Interval control, events & async:** `ASKTIME`, `FORMATTIME`, `DELAY`, `POST`, `WAIT EVENT`, `START`, `RETRIEVE`, `CANCEL`, `RUN TRANSID`, `FETCH CHILD`, `FETCH ANY`, `FREE CHILD`.
  - **Queues & named counters:** `WRITEQ TS`, `READQ TS`, `DELETEQ TS`, `WRITEQ TD`, `READQ TD`, `DELETEQ TD`, `INQUIRE TDQUEUE`, `SET TDQUEUE`, `DEFINE COUNTER`/`DCOUNTER`, `GET COUNTER`/`DCOUNTER`, `QUERY COUNTER`/`DCOUNTER`, `UPDATE COUNTER`/`DCOUNTER`, `REWIND COUNTER`/`DCOUNTER`, `DELETE COUNTER`/`DCOUNTER`.
  - **Web, HTTP & documents:** `DOCUMENT CREATE`, `DOCUMENT INSERT`, `DOCUMENT SET`, `DOCUMENT RETRIEVE`, `WEB OPEN`, `WEB CONVERSE`, `WEB SEND`, `WEB RECEIVE`, `WEB CLOSE`, `WEB PARSE URL`, `WEB EXTRACT`, `WEB READ HTTPHEADER`, `WEB WRITE HTTPHEADER`, `WEB STARTBROWSE/READNEXT/ENDBROWSE HTTPHEADER`, `EXTRACT WEB`, `EXTRACT TCPIP`.
  - **System & resource inquiry:** `INQUIRE FILE`, `SET FILE`, `INQUIRE PROGRAM`, `INQUIRE TRANSACTION`, `INQUIRE SYSTEM`, `INQUIRE APPKEY`, `CHANGE PASSWORD`, `VERIFY PASSWORD`, `SIGNON`, `SIGNOFF`, `BIF DEEDIT`.
- **Engine-only commands** recognized for structural extraction.
- **Name-only commands** explicitly refused by name with a diagnostic rather than silently ignored.

---

<a id="evidence-ladders-and-where-it-stands"></a>

## Evidence ladders and where it stands

GitGalaxy tracks two complementary evidence ladders ([`definition_of_done.md`](../../../docs/language_status/definition_of_done.md)):

1. **The `L0–L5` det-translator ladder** ([`evidence_report.py`](../../../tests/tools/evidence_report.py), published on the [`generated` branch](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/README.md)): measures the **deterministic translator (`det`)** across every program of the burned estates.
2. **The `E0–E4` evidence-record ladder** ([`estate_evidence.py`](../../../tests/tools/estate_evidence.py), [per-program records](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence/README.md)): rolls up the committed `evidence.json` records.

<a id="measuring-the-proof-coverage-and-mutation"></a>

The counts at each level, per estate and in total, the mutation kill rate ([`mutation_testing.md`](../../../docs/language_status/mutation_testing.md)),
the crucibles and the era table are generated, not written here: see the [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md). Each number there names the
artifact it was read from and the commit it was rendered at.

---

<a id="what-the-harness-adds-when-a-model-writes-the-java"></a>

## What the harness adds when a model writes the Java

Strong models can write Java from COBOL. The question a team has to answer is whether that Java does what the
COBOL did, and on CICS the model cannot answer it by reading. In a small experiment
([#10920](https://github.com/squid-protocol/gitgalaxy/issues/10920), 2026-12-11), Claude Sonnet and Opus wrote Java for
three burned programs at four levels of help. Each result was checked with the same equivalence harness.

![Slide: programs matching the COBOL for a model alone, the deterministic translator, a model with the test harness, and a model with the harness rewriting the translated Java, with tokens per run](../../../docs/java_like/llm_translation_slide_2026-12-11.svg)

PowerPoint-ready copy: [PNG](../../../docs/java_like/llm_translation_slide_2026-12-11.png).

<details>
<summary>The numbers behind the chart (dated snapshot, 2026-12-11)</summary>

| Level of help | Sonnet | Opus |
|---|---|---|
| Model alone: writes once, no harness | 1 of 3 (batch only; CICS 0 of 2) | 1 of 3 (batch only; CICS 0 of 2) |
| Model + harness, no translated Java | 3 of 3 (1 on the first try) | 2 of 2 (1 on the first try)¹ |
| Model + harness, rewriting the det port | 3 of 3 (2 on the first try) | 3 of 3 (2 on the first try) |
| Deterministic translator, no model | 3 of 3 | |

Programs: CardDemo READACCT (batch), CBSA INQCUST (CICS, VSAM, abend handler) and the GenApp update-customer chain
(CICS, Db2, four programs). One run per cell, so this shows a direction, not a rate. ¹ One run was left out because
it read translated Java. Without the harness, the CICS runs matched 24 to 27 of 30 INQCUST scenarios and 4 of 6 GenApp
scenarios. Data and briefs: the #10920 comments.

</details>

**How the tools help.**
- **The harness answers the questions the model has to guess.** Every CICS run without the harness came close, and
  every one missed scenarios that turn on a runtime convention, for example what an abended STARTBR or READPREV
  records, what a failed SYNCPOINT ROLLBACK records, or whether a LINK passes a DTO or bytes. The models listed
  these as guesses in their notes. With the harness in the loop, they ran the scenario, saw the
  difference and fixed it, usually in one more try.
- **The CICS, Db2 and LE models are the reference.** The models learned the runtime from our `CicsTask`,
  the generated DTOs and the harness verdicts, not from IBM manuals. The harness compares against GnuCOBOL plus those
  models, so a pass carries the evidence level, scenario counts and coverage of the [evidence ladders](#evidence-ladders-and-where-it-stands).
- **The det port is the fallback and the best starting point.** It matches on every scenario with no model. A model
  that starts from it to write cleaner Java reaches a match on the first try more often. New tokens were about the same as without it. Counting cached re-reads, it used fewer
  on the CICS programs and more on the batch program.

So the scarce part is not getting Java. It is knowing the Java behaves like the COBOL, scenario by scenario, with the
evidence written down. That is what the harness, the runtime models and the evidence record provide, whoever writes
the Java. The [Java-likeness page](../../../docs/java_like/README.md) covers the clean-up pass this enables.

---

<a id="where-the-journey-stands"></a>

## Where the journey stands

Being useful on a CICS estate takes three jobs. Scanning inventories every member and maps how they connect.
Checking shows what each program does, by evidence level, on the burned estates the translator was built against.
Running the system around the programs (batch, files, messaging, databases) is the Open World work in
[#4890](https://github.com/squid-protocol/gitgalaxy/issues/4890)-[#4894](https://github.com/squid-protocol/gitgalaxy/issues/4894).

The state of each part of an estate is counted from the code in the "Capability ledger" section of the
[progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md). The hand-written map that stood here (dated 2026-10-29) was removed as stale.

---

<a id="the-forges"></a>

## The forges

| Module | Generates from the verified facts |
|---|---|
| [`cobol_to_java_spring_forge.py`](cobol_to_java_spring_forge.py) | JPA entities and DTOs from record layouts |
| [`cobol_to_java_repository_forge.py`](cobol_to_java_repository_forge.py) | Spring Data repositories for VSAM files |
| [`cobol_to_java_sequential_forge.py`](cobol_to_java_sequential_forge.py) | Plain record classes for sequential files, tables as lists |
| [`cobol_to_java_db2_forge.py`](cobol_to_java_db2_forge.py) | JDBC repositories for embedded Db2 |
| [`cobol_to_java_batch_forge.py`](cobol_to_java_batch_forge.py) | Spring Batch jobs from JCL, and the batch runtime: `CobolFiles` (`FILE STATUS` per I/O statement). `Sysout` (`DISPLAY`), `CobolAbend` and `MainframeClock` ship in every project with a program, CICS-only and CALLed ones too |
| [`cobol_to_java_transaction_forge.py`](cobol_to_java_transaction_forge.py) | REST endpoints for CICS transactions, `CicsTask` (a task's commands as calls), and the COMMAREA classes, which read and write their own bytes (`fromRecord` / `toRecord`) |
| [`cobol_to_java_screen_forge.py`](cobol_to_java_screen_forge.py) | BMS maps as view models and web views |
| [`cobol_to_java_call_forge.py`](cobol_to_java_call_forge.py) | `CALL` / `LINK` / `XCTL` as service-to-service calls (`CobolRef` for `BY REFERENCE`) |
| [`cobol_to_java_messaging_forge.py`](cobol_to_java_messaging_forge.py) | TS / TD queues and IBM MQ as messaging ports |
| [`cobol_to_java_uow_forge.py`](cobol_to_java_uow_forge.py) | Units of work as `@Transactional`, handlers as exception mapping |
| [`cobol_to_java_compare_forge.py`](cobol_to_java_compare_forge.py) | `CobolCompare`: alphanumeric comparison in the program's collating sequence |
| [`cobol_to_java_decoder_forge.py`](cobol_to_java_decoder_forge.py) | The EBCDIC and `COMP-3` decoder utility (record fields themselves go through the generated `CobolRecords`) |
| [`cobol_to_java_service_forge.py`](cobol_to_java_service_forge.py), [`cobol_to_java_api_contract_forge.py`](cobol_to_java_api_contract_forge.py) | Service classes (the port's home) and API contracts |
| [`cobol_to_java_build_forge.py`](cobol_to_java_build_forge.py), [`cobol_to_java_test_forge.py`](cobol_to_java_test_forge.py) | The Maven / Gradle build and the generated tests |
| [`cobol_to_java_skeleton_forges.py`](cobol_to_java_skeleton_forges.py), [`cobol_to_java_common.py`](cobol_to_java_common.py) | The skeleton-driven forges as one pipeline, and their shared pieces |
| [`cobol_to_java_worklist.py`](cobol_to_java_worklist.py) | The migration worklist: every fact the generators refused to guess |
| [`cobol_to_java_port_tickets.py`](cobol_to_java_port_tickets.py) | The porting tickets and their rules (including, per EXEC CICS LINK target, its generated contract DTO and the rule that `task.link` takes it, #10645) |
| [`port_runner.py`](port_runner.py), [`cobol_to_java_guardrail.py`](cobol_to_java_guardrail.py), [`proof_reach.py`](proof_reach.py) | The porting loop's runner (`run` / `refine` / `submit` / `prove` / `review` / `status`), the inventory guardrail, and proof reachability verification |
| [`java_target.py`](java_target.py) | The target config (below) |
| `cics_task_*.py` ([`areas`](cics_task_areas.py), [`association`](cics_task_association.py), [`conditions`](cics_task_conditions.py), [`containers`](cics_task_containers.py), [`counters`](cics_task_counters.py), [`faults`](cics_task_faults.py), [`filecontrol`](cics_task_filecontrol.py), [`storage`](cics_task_storage.py), [`taskcontrol`](cics_task_taskcontrol.py), [`tdqueues`](cics_task_tdqueues.py), [`terminal`](cics_task_terminal.py), [`time`](cics_task_time.py), [`tsqueues`](cics_task_tsqueues.py), [`uctranst`](cics_task_uctranst.py), [`urimap`](cics_task_urimap.py), [`web`](cics_task_web.py)) | The `CicsTask` runtime the transaction forge emits, one command family per module (split out by #5274) |
| [`cobol_to_java_names.py`](cobol_to_java_names.py) | One clean-room key to Java name mapping, so every forge names a program the same way |
| [`shared_literals.py`](shared_literals.py) | Which fields no 88-level names are still a closed set of codes (#10907): a field every program only moves a literal into, compares with a literal, tests in an `EVALUATE ... WHEN literal`, or gives a `VALUE`. `literal_uses` returns each such field's literals, whether any enclosing group is also named (`closed`), or the reason it is refused (read as data, passed to a CALL, subscripted, `REDEFINES`, arithmetic, a range test). `shared_domain` turns two or more literals into a seeded enum marked `source: literals`. Changes no translation |
| [`shared_domain.py`](shared_domain.py) | The estate's shared domain package plan and naming glossary, seeded from copybooks and from the groups programs declare themselves (#10923): which programs share which record groups, the fields and 88-level enums of each, one Java name per COBOL name. Groups of the same layout and names declared in different copybooks are one class; near-matches are reported, not merged. A program's own group is listed only when it is the same record as one in another file (a nested group only as a hand copy of a copybook's). A program's group that only wraps one copybook (`01 WS-CUST-DATA. COPY CUSTOMER.`) names a unit: an I/O area of that name takes the copybook's record, and a headerless member is one record holding its groups (#10907). So is every other group of a program's own that an I/O verb takes as one area (an adapter operation's, or any `EXEC CICS` `INTO` / `FROM` / `COMMAREA` outside the map commands, `EXEC DLI` `INTO` / `FROM` and the I/O area of a `CBLTDLI` / `AIBTDLI` call): one with no copybook, also when only one program declares it, or a wrapper of several members, referencing theirs. A line of literals, an elementary item and a group with items of its own beside a `COPY` or an `OCCURS` member stay untyped; a computed name that would shadow a `java.lang` class takes the suffix `Record`. A group a program names as a record key (RIDFLD, RECORD KEY) is a record of its own, also when nested in a copybook record, which then references it (`CustomerKey`). `python -m gitgalaxy.tools.cobol_to_java.shared_domain ESTATE --out DIR`; an earlier `--glossary` keeps its reviewed names. `prompt_section` renders one case's share of the plan for its cleanup prompt (`tests/tools/java_cleanup.py brief`). The plan also carries the adapter interfaces of `shared_adapters.py`. Changes no translation |
| [`shared_adapters.py`](shared_adapters.py) | One adapter interface per external resource an estate's programs use (#10923): a native file by its ASSIGN name, a CICS file, a TS or TD queue, a Db2 table, a program reached by LINK or XCTL (with its COMMAREA), a BMS map by MAPSET and MAP (with its symbolic map area), each with its operations, data areas, record keys (RIDFLD, RECORD KEY) and the programs using it. A resource held in a data item resolves only through a VALUE nothing in the program writes; otherwise it is listed as unnamed. Part of the shared domain plan; changes no translation |
| [`cobol_to_java_agent_forge.py`](cobol_to_java_agent_forge.py) | Packages isolated COBOL logic slices into JSON task tickets for an LLM porter |
| [`batch_test_harness.py`](batch_test_harness.py) | `gitgalaxy cobol test-batch`: runs extraction, scaffolding and Maven compilation across many repositories |

The generated skeleton alone is not a port. On the
[CICS crucible](../../../docs/language_status/cics_crucible.md) it compiles for all cases, but
its unported skeleton services pass no scenario. The ported ones pass them all.

---

<a id="choosing-the-java-you-get-the-target-config"></a>

## Choosing the Java you get: the target config

`gitgalaxy cobol to-java` writes Java 17 / Spring Boot 3.2.4 / Maven / PostgreSQL / Lombok by default. A
YAML (or JSON) config picks something else. GitGalaxy reads it with its own YAML reader, so
PyYAML is not needed:

```sh
gitgalaxy cobol to-java --init-config modernize.yaml          # an annotated file with every option and its default
gitgalaxy cobol to-java <staging dir> --config modernize.yaml
```

| Section | Options |
|---|---|
| `project` | `package`, `group_id`, `artifact_id`, `version`, `description`, `header_file` |
| `java` | `version` (`17`, `21`), `build_tool` (`maven`, `gradle`), `data_classes` (`lombok`, `plain`), `dto_style` (`class`, `record`) |
| `spring_boot` | `version` (any `3.x.y`) |
| `database` | `engine` (`postgresql`, `db2`, `oracle`, `mysql`, `h2`), `ddl_auto`, `username`, `show_sql` (no password: set `SPRING_DATASOURCE_PASSWORD` at runtime) |
| `features` | `rest_controllers`, `services`, `batch`, `ebcdic_decoder`, `mock_services`, `agent_tickets` |

Every key is validated. An unknown key or an unsupported value stops the run with an error naming
it. Explicit `--pkg` / `--header` flags override the file. Without `--config` the output is
unchanged. Every supported combination is compile-checked by
[`tests/tools/java_target_matrix.py`](../../../tests/tools/java_target_matrix.py), which generates
CardDemo under every supported config and runs the real Maven / Gradle build.

---

<a id="limits"></a>

## Limits

- **The oracle is GnuCOBOL, not IBM z/OS.** Every equivalence check compares the Java port with the
  COBOL program compiled by `cobc (GnuCOBOL) 3.1.2.0` plus our CICS stub (`tests/equivalence/cics/ggcics.c`),
  IBM Language Environment services modeled only where IBM documents them (`tests/equivalence/le/`),
  and Db2 Community Edition for Linux standing in for Db2 for z/OS. Anything IBM leaves undocumented
  is refused, not guessed. Every known or suspected difference from z/OS, and whether a checked
  program reaches it, is recorded in the
  [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md)
  (for example `C9`: a `POINTER` is 8 bytes on 64-bit Linux vs. 4 bytes on 31-bit z/OS; `D1`: text
  compares in ASCII order unless routed through `CobolCompare`). Checking against captured z/OS
  mainframe traces is [#4050](https://github.com/squid-protocol/gitgalaxy/issues/4050).
- **These are burned estates.** The burned estates and the CICS crucible are public, and the
  translator and runtime were built against them, so their scores are development results, not
  blind-estate results. The protocol for a blind first-contact trial is in
  [`fresh_estate_trials.md`](../../../docs/language_status/fresh_estate_trials.md), and the first trial's record in
  [`blind1_proof_run.md`](../../../docs/language_status/blind1_proof_run.md).
- **"Proven" covers the paths the scenarios execute, not all possible inputs.** Read every equivalence
  claim alongside its paragraph coverage (`L3`), net branch coverage (`L4`), and mutation score.
  Direct mutation testing of `det`-generated ports (`L5`) is tracked in
  [#4628](https://github.com/squid-protocol/gitgalaxy/issues/4628).
- **Callee holes cap the caller at `L1` / `E1`.** If a program `LINK`s or `CALL`s a target that still
  has a hole (or lacks an executed-equivalent record), the caller cannot reach `L2` / `E2` until the
  callee is closed ([#4803](https://github.com/squid-protocol/gitgalaxy/issues/4803)).
- **Translating the code is not migrating the system.** Data migration and reconciliation, JCL job
  scheduling, external partner interfaces, batch window performance, RACF/CICS security rules, and
  cutover orchestration are not measured ([#4514](https://github.com/squid-protocol/gitgalaxy/issues/4514)).
- **A person approves every port.**

---

## Explore further

| Resource | What it contains |
|---|---|
| [Evidence reports (`generated` branch)](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/README.md) | Live `L0–L5` per-program scorecards across all the burned estates, refreshed on every push to `main` |
| [Per-program evidence records (`generated` branch)](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence/README.md) | Per-program equivalence, coverage, and mutation records (`E0–E4`) |
| [Definition of done](../../../docs/language_status/definition_of_done.md) | The charter defining `L0–L5`, `E0–E4`, agreed refusals, and estate completion |
| [Deterministic port design (`det_port_design.md`)](../../../docs/language_status/det_port_design.md) | Architecture of `det/`, `cobolrt`, `--style structured`, `--typed`, and `det_refine` |
| [CICS command spec (`cics_command_spec.md`)](../../../docs/language_status/cics_command_spec.md) · [Live spec status](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/cics_spec_status.md) | How each CICS command is specified once and compiled into both the Java and C runtimes |
| [Oracle assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md) | Every `MATCHED`, `ASSUMED`, `DIFFERS`, and `REFUSED` rule between our oracle and IBM z/OS |
| [CICS crucible](../../../docs/language_status/cics_crucible.md) · [Mutation testing](../../../docs/language_status/mutation_testing.md) · [Porting loop](../../../docs/language_status/porting_loop.md) | The CICS trap corpus, mutation testing methodology, and the feedback loop for model/human ports |
| [Offline readiness scanner (`gitgalaxy/tools/readiness`)](../readiness/README.md) | `gitgalaxy assess`, CICS era tagging (`era_tags.py`), and zero-leakage schema validation |
| [Mainframe structural extraction (`cobol_to_cobol`)](../cobol_to_cobol/README.md) | `gitgalaxy cobol refractor`, dead-code reaper, DAG architect, EBCDIC unpacker, and JCL/DDL forges |
| [Mainframe test suite (`tests/cobol_mainframe`)](../../../tests/cobol_mainframe/README.md) | How the extraction, compilation matrix, equivalence, and ratchets are tested in CI |

## Further reading (wiki)

Longer write-ups of each step. Where a page and this README disagree, this README, the
[definition of done](../../../docs/language_status/definition_of_done.md) and the live
[progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md) are current.

| Page | What it covers | Read it knowing |
|---|---|---|
| [The equivalence harness](../../../docs/wiki/05-20-equivalence-harness.md) | The proof pipeline, a worked COACTVWC example, and its honest limits | Its "no fresh-estate trial yet" predates the blind trial that began 2026-11-07 |
| [Ported programs, det vs model](../../../docs/wiki/05-19-proven-cobol-to-java-ports.md) | What a proof compares, deterministic vs model ports, commands | Its counts are a 2026-10-02 snapshot, before evidence levels; containers and WEB are now modeled |
| [Recipe: equivalence testing](../../../docs/wiki/cookbook/cobol-equivalence-testing.md) | Runnable recipes: generated inputs, an estate that ships no data | Recipe 2's draft-PR note is stale; the generated cases are on `main` |
| [Recipe: estate to Spring Boot](../../../docs/wiki/cookbook/scaffold-spring-boot.md) | `gitgalaxy cobol to-java`, `port_runner` det, prove, review, end to end | Its "compilable" claims mean the project compiles, not that it is equivalent; its program counts are a 2026-10-02 snapshot |
| [The facts step](../../../docs/wiki/05-01-legacy-refraction-controller.md) | `gitgalaxy cobol refractor --scan` and the facts each program gets | Current |
| [Spring Boot scaffolding](../../../docs/wiki/05-02-spring-boot-scaffolding.md) | The generated skeleton: build file, config, EBCDIC decoding | A skeleton that compiles is not a checked port |
| [Entity and memory mapping](../../../docs/wiki/05-03-entity-and-memory-mapping.md) · [API and service contracts](../../../docs/wiki/05-04-api-and-service-contracts.md) | The entity, REST and service forges | "Compilable" mock services are not runtime correctness |
| [Porting tickets](../../../docs/wiki/05-05-autonomous-agent-tickets.md) | Tickets for model or human porters | Describes the older JSON tickets; current tickets are `ai_agent_jobs/<P>_port_ticket.md` from `port_runner` |
| [Batch test harness](../../../docs/wiki/05-06-batch-test-harness.md) | The Maven compile check of generated projects | A compile check, not a proof |
| [Scan parity](../../../docs/wiki/05-18-cobol-java-scan-parity.md) | The same programs scanned as COBOL, as the det port and as a model port | Current |
