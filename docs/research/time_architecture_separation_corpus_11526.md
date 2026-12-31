---
description: "Pre-registered 18-repository hand-labelled corpus with the Apollo 11 AGC (Luminary099) as anchor for the #11526 time-architecture separation test."
---

# Time-Architecture Separation Test: Pre-Registered Corpus (#11526)

Part of #11518 (the time-management axis). Machine-readable manifest: [time_architecture_separation_corpus_11526.json](time_architecture_separation_corpus_11526.json).

## Discipline: Label First, Measure Second

Per #11526 and `CLAUDE.md`, a profile that cannot separate known temporal architectures is worse than no profile. This corpus is **pre-registered and committed before #11525 (the clock card) is implemented or run against any repository in this set**:

- **Engine SHA at pre-registration:** `89cff93876` (prior to #11525).
- **Status:** `measured_failed` on 2026-12-30. See the [scoring rules](time_architecture_separation_plan_11526.md) and the [result](time_architecture_separation_results_11526.md). The labels are unchanged.
- **Method:** Every label, expected rung, expected stance, primary/secondary shape, and Apollo AGC ground-truth budget number below was written by reading real source files in each pinned repository — never by inspecting engine output.
- **Third-party code:** No source code from these repositories is committed (`docs/research/third-party-material-policy.md`). Each repository is pinned by full 40-character commit SHA and verified license.

## The 18-Repository Corpus (6 Groups × 3 Repositories)

| Group | ID | Repository | Commit | Languages | Expected Rung | Expected Stance | Primary Shape | Secondary Shape(s) |
|---|---|---|---|---|---|---|---|---|
| **preemptive** (anchor) | `apollo11-luminary099` | `chrislgarry/Apollo-11` (`Luminary099/`) | `d2474c7793` | AGC assembly | `time-arbitrating` | `self_hosted` | `preemptive` | `clockwork` |
| **preemptive** | `freertos-kernel` | `FreeRTOS/FreeRTOS-Kernel` | `c47de1b5fa` | C | `time-arbitrating` | `self_hosted` | `preemptive` | `clockwork` |
| **preemptive** | `threadx` | `eclipse-threadx/threadx` | `b2868c3d28` | C | `time-arbitrating` | `self_hosted` | `preemptive` | `clockwork` |
| **linear** | `zopeneditor-sample` | `IBM/zopeneditor-sample` | `8f9835308d` | COBOL, JCL, PL/I | `time-blind` | `passive` | `linear` | — |
| **linear** | `carddemo` | `aws-samples/aws-mainframe-modernization-carddemo` | `59cc6c2fd7` | COBOL, JCL, BMS | `time-aware` | `delegated` | `linear` | `reactive` |
| **linear** | `ripgrep` | `BurntSushi/ripgrep` | `6892bc2b7e` | Rust | `time-blind` | `passive` | `linear` | — |
| **reactive** | `spring-petclinic` | `spring-projects/spring-petclinic` | `3be767b4d6` | Java | `time-aware` | `delegated` | `reactive` | — |
| **reactive** | `gin` | `gin-gonic/gin` | `43fe48e8a0` | Go | `time-aware` | `delegated` | `reactive` | — |
| **reactive** | `express` | `expressjs/express` | `9a34acf03c` | JavaScript | `time-aware` | `delegated` | `reactive` | — |
| **queued** | `asynq` | `hibiken/asynq` | `b40eda466c` | Go | `time-aware` | `mixed` | `queued` | `clockwork` |
| **queued** | `rq` | `rq/rq` | `2a41c55348` | Python | `time-aware` | `delegated` | `queued` | `clockwork` |
| **queued** | `bullmq` | `taskforcesh/bullmq` | `9ef67b8434` | TypeScript | `time-aware` | `delegated` | `queued` | `clockwork` |
| **clockwork** | `supercronic` | `aptible/supercronic` | `f3c366a413` | Go | `time-aware` | `delegated` | `clockwork` | — |
| **clockwork** | `schedule` | `dbader/schedule` | `82a43db1b9` | Python | `time-aware` | `passive` | `clockwork` | — |
| **clockwork** | `node-cron` | `node-cron/node-cron` | `c1de4fb3b1` | TypeScript | `time-aware` | `delegated` | `clockwork` | — |
| **time_blind** | `gson` | `google/gson` | `854c8255b6` | Java | `time-blind` | `passive` | `none` | — |
| **time_blind** | `serde-json` | `serde-rs/json` | `afdf6fc672` | Rust | `time-blind` | `passive` | `none` | — |
| **time_blind** | `pyyaml` | `yaml/pyyaml` | `a93e028b5f` | Python | `time-blind` | `passive` | `none` | — |

## Anchor Ground Truth: Apollo 11 AGC (`Luminary099`)

Read directly from `chrislgarry/Apollo-11` (`d2474c779319edc653d745d397222b99431ca57f`), subdirectory `Luminary099/`:

- **Scheduler & Priority Rule:** `EXECUTIVE.agc` (`NOVAC`, `FINDVAC`, `CHANJOB`, `EJSCAN`, lines 37–60, 166–198, 210–266, 388–418) manages jobs by priority (`PRIORITY > 0` active, `< 0` dormant, `-0` free). When a higher-priority job arrives, `NEWJOB` is set and the running job yields at `CCS NEWJOB` / `CHANG1` / `CHANG2` checkpoints; hardware interrupts (`T3RUPT`/`WAITLIST`, `T4RUPT`, `T5RUPT`, `T6RUPT`, `KEYRUPT`, `UPRUPT`) preempt immediately.
- **Hard Budget Table (syntactic presence pre-classified):**

| Budget | Ground-Truth Value | Source Citation | Syntactically Present? | Expected Bounds-Channel Status |
|---|---|---|---|---|
| Dynamic core sets | `7` (+ core set 0 = 8 total; overflow `OCT 1202`) | `EXECUTIVE.agc:157-160, 207-208` | **Yes** (`NO.CORES DEC 7`) | `recoverable` |
| Core-set stride | `12` words (84D total) | `EXECUTIVE.agc:318`, `ERASABLE_ASSIGNMENTS.agc:374` | **Yes** (`COREINC DEC 12`) | `recoverable` |
| VAC areas | `5` (overflow `OCT 1201`) | `EXECUTIVE.agc:134-147`, `ERASABLE_ASSIGNMENTS.agc:434-443` | **No** (5 unrolled `CCS VACnUSE` checks, no `DEC 5`) | `structural_miss_expected` |
| VAC area size | `43` words (`ERASE +42D`) | `ERASABLE_ASSIGNMENTS.agc:434-443` | **Yes** (`VAC1..VAC5 ERASE +42D`) | `recoverable` |
| Waitlist task slots | `9` tasks (8 delta-Ts; overflow `OCT 1203`) | `WAITLIST.agc:47-56, 86, 245-266`, `ERASABLE_ASSIGNMENTS.agc:829-830` | **No** (`LST1 +7` / `LST2 +17D` and unrolled `DXCH` shifts) | `structural_miss_expected` |
| Kepler/Lambert iteration cap | `20` passes | `CONIC_SUBROUTINES.agc:214-217, 604-606`, `ORBITAL_INTEGRATION.agc:862-864` | **Yes** (`SSP ITERCTR 20D`) | `recoverable` |
| Powered-flight Lambert cap | `5` passes | `ORBITAL_INTEGRATION.agc:867-870` | **Yes** (`SSP ITERCTR 5` under `AVEGFLAG`) | `recoverable` |
| Restart checkpoint groups | `6` groups (`PHASE1`..`PHASE6`) | `ERASABLE_ASSIGNMENTS.agc:466-479` | **No** (6 named `-PHASEn`/`PHASEn` register pairs) | `structural_miss_expected` |
| Guidance cycle period | `200` centiseconds (2.00 s) | `FIXED_FIXED_CONSTANT_POOL.agc:117`, `RESTART_TABLES.agc:253-267` | **Yes** (`2SECS DEC 200`) | `recoverable` |

## Source-Backed Justifications by Group

### 1. Preemptive (`time-arbitrating`, `self_hosted`)
- **`apollo11-luminary099`**: See anchor table above.
- **`freertos-kernel`**: `tasks.c:478` declares `pxReadyTasksLists[configMAX_PRIORITIES]`, `tasks.c:202-210` selects highest priority, `tasks.c:4828` (`xTaskIncrementTick`) and `tasks.c:5212,5297` (`vTaskSwitchContext`) drive preemptive tick scheduling, and `tasks.c:2505` (`vTaskDelay`) provides bounded tick blocking.
- **`threadx`**: `common/inc/tx_api.h:2106-2112` enforces `TX_MAX_PRIORITIES`, `common/src/tx_thread_system_preempt_check.c:65` arbitrates preemption-threshold switching, and `common/src/tx_thread_time_slice.c:69` / `tx_timer_expiration_process.c:72` enforce quanta and timers.

### 2. Linear (`linear` batch & CLI pipelines)
- **`zopeneditor-sample`**: Pinned mainframe batch corpus (`tests/cobol_mainframe/corpora.json`). `JCL/RUN.jcl` executes `COBOL/SAM1.cbl` / `SAM2.cbl` and PL/I programs sequentially to completion; no CICS, no timers, no deadlines.
- **`carddemo`**: Pinned mainframe estate (`tests/cobol_mainframe/corpora.json`). Primarily JCL batch jobs (`app/jcl/*.jcl` + `CB*` COBOL programs) with a secondary CICS online transaction tier (`CO*` programs, `COBSWAIT.cbl`), testing honest `linear` + `reactive` mixture recovery.
- **`ripgrep`**: `crates/core/main.rs:44, 77-88, 107-160` parses CLI flags, runs single-threaded or parallel directory search, prints matches, and exits with `ExitCode`. No server loop or timers.

### 3. Reactive (`time-aware`, `delegated`)
- **`spring-petclinic`**: `PetClinicApplication.java:33` delegates lifecycle to `SpringApplication.run`; `OwnerController.java:72-89` (and sibling controllers) register `@GetMapping`/`@PostMapping` handlers with no internal scheduler.
- **`gin`**: `gin.go:581, 602, 656` delegates serving to Go `net/http` (`ListenAndServe`, `ListenAndServeTLS`) and `http3.ListenAndServeQUIC`.
- **`express`**: `lib/application.js:591-599` delegates to Node.js `http.createServer(this)`.

### 4. Queued (`time-aware`, broker-backed workers + secondary `clockwork`)
- **`asynq`**: `server.go:36-51, 102, 152, 202, 401-416` implements a Redis-backed worker server with `Concurrency` bounds, weighted `Queues`, `RetryDelayFunc`, `defaultShutdownTimeout = 8 * time.Second`, and periodic `heartbeater`.
- **`rq`**: `rq/worker/base.py:621, 1158` runs the Redis dequeue loop (`work`, `dequeue_job_and_maintain_ttl`) with `DEFAULT_WORKER_TTL = 420` and `DEFAULT_RESULT_TTL = 500` (`rq/defaults.py:53, 64`) plus `rq/scheduler.py` and `rq/cron.py`.
- **`bullmq`**: `src/classes/worker.ts:200, 304-308, 342-345, 692, 1434` implements a Redis worker with bounded `concurrency`, `lockDuration: 30000`, `lockRenewTime`, `asyncFifoQueue` backpressure, and periodic `stalledInterval: 30000` sweeps.

### 5. Clockwork (`time-aware`, self-waking cron/ticker schedulers)
- **`supercronic`**: `cron/cron.go:125-132, 170-186` computes `expression.Next(t)` and blocks on `time.After(time.Until(t))` to fire crontab jobs.
- **`schedule`**: `schedule/__init__.py:79, 89, 120, 162, 672, 700-733` computes `next_run` against `datetime.datetime.now()` and sleeps via `time.sleep(delay_seconds)`.
- **`node-cron`**: `src/scheduler/runner.ts:58, 166-174, 237, 418` arms self-rescheduling `setTimeout(heartBeat, getDelay(expectedNextExecution))` timers with drift/safe-range clamping.

### 6. Time-Blind (`time-blind`, `passive`, I/O libraries with no deadlines/timers)
- **`gson`**: `JsonReader.java:250, 322` and `JsonWriter.java:202, 231` perform blocking `java.io.Reader`/`Writer` I/O with zero timers, deadlines, or threads.
- **`serde-json`**: `src/de.rs:75-82, 2624-2626` and `src/ser.rs:24-65` perform blocking `std::io::Read`/`Write` I/O with zero clocks, deadlines, or concurrency.
- **`pyyaml`**: `lib/yaml/reader.py:178` (`stream.read`) and `lib/yaml/emitter.py:795-900` (`stream.write`) perform blocking stream I/O with zero timeouts, timers, threads, or async constructs.

## Phase 2 Protocol (Once #11525 Lands)

1. Run the #11525 clock card across all 18 pinned commits above.
2. Record the **actual separation observed** as a 6×6 confusion matrix with every confusion named (never a single summary score).
3. Audit the AGC `agc_ground_truth.budgets` table: verify recovery of the 6 `syntactically_present` bounds and enumerate/explain every miss (both expected structural misses and any unexpected literal misses).
4. For **every disagreement** between pre-registered label and computed profile, read the real source lines behind the disagreement and record a source-verified verdict (`status == "validated"` style).
5. Publish the outcome — pass or fail — and update #11518. If the shape mixture fails to separate the labelled groups (e.g., cannot distinguish clockwork from linear batch), record it as a negative result and do not ship the clock card.
