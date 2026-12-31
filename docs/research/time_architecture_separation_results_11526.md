---
description: "Result of the #11526 time-architecture separation test: the clock card and the time-blindness grade both fail."
---

# Time-Architecture Separation Test: Result (#11526)

**Both repo-level verdicts fail.** The clock card names the right shape for 9 of 18 repositories, against a pass mark of 15. The time-blindness grade is right for 24 of 40 sampled files, against 36. Of the five kinds of fact underneath, two reach the 90% mark, and one of those was barely tested.

The [scoring rules](time_architecture_separation_plan_11526.md) were [posted](https://github.com/squid-protocol/gitgalaxy/issues/11526#issuecomment-8241489970) before the first scan, and the [labels](time_architecture_separation_corpus_11526.md) before the clock card existed. All 36 scans (18 repositories, two engines) finished on the first run, on 2026-12-30.

## Part 1: the clock card

| Condition | Needed | Frozen rules `2ab42aa5de` | Released v2.14.0 |
|---|---|---|---|
| 1. Shape | 15 of 18 | **9: fail** | 10: fail |
| 2. Each group at least 2 of 3 | all six | **fail** (queued 0, clockwork 0, time-blind 1) | fail (queued 0, clockwork 1, time-blind 1) |
| 3. No clockwork / linear mix-up | none | pass | pass |
| 4. Rung | 15 of 18 | **11: fail** | 11: fail |
| 5. Stance | 15 of 18 | **13: fail** | 13: fail |

Always answering `time-aware` scores 10 on rung. Without Apollo, whose shape cannot fail, shape is 8 of 17 (v2.14.0: 9). The fixes made shape one worse.

Shape, frozen rules. Rows are labels, columns are what the card said:

| | preemptive | linear | reactive | queued | clockwork | none |
|---|---|---|---|---|---|---|
| **preemptive** | 2 | | 1 | | | |
| **linear** | | 3 | | | | |
| **reactive** | | | 3 | | | |
| **queued** | | | 2 | | 1 | |
| **clockwork** | | | 1 | 1 | | 1 |
| **none** (time-blind) | | 2 | | | | 1 |

### Every disagreement, read in the source

| Repository | Label -> card | Verdict |
|---|---|---|
| threadx | shape preemptive -> reactive | Card wrong. It found three scheduler sites, and none is the real scheduler: two Win32 timer loops and a `taskYIELD` macro in a compatibility layer. `tx_thread_system_preempt_check.c` gave nothing |
| asynq | shape queued -> clockwork; rung aware -> arbitrating | Card wrong. The worker's periodic tickers outvote its queue. The rung comes from one terminal-dashboard loop (`tools/asynq/cmd/dash/dash.go:163`) |
| rq | shape queued -> reactive | Card wrong. `signal.signal` shutdown hooks count as request handlers |
| bullmq | shape queued -> reactive; rung aware -> arbitrating; stance delegated -> mixed | Shape wrong. Rung and stance are arguable: the Go port has its own dispatch loop (`golang/worker.go:529`), which the label does not mention |
| supercronic | shape clockwork -> queued; rung aware -> arbitrating; stance delegated -> mixed | Card wrong. One-slot signal channels count as queues, and a file-watcher loop (`main.go:198`) counts as a scheduler |
| schedule | shape clockwork -> none | Card wrong. The library compares dates with the clock, which no channel reads. v2.14.0 was right for a poor reason: a `sleep` between jobs in a counted loop |
| node-cron | shape clockwork -> reactive | Card wrong. The timer that re-arms itself (`runner.ts:174`) is one vote against many `async` and `await` files |
| gson | shape none -> linear; rung blind -> aware | Card wrong. The rung rests on `synchronized` blocks and on `ThreadLocal.get()` (`Gson.java:349`) read as waiting for a future |
| pyyaml | shape none -> linear | Card wrong. It is a library. The likely cause, not traced, is the `main` blocks in `setup.py` and a packaging smoke test |
| zopeneditor-sample | rung blind -> aware | Arguable. JCL `COND` guards and one `TIME` card are real, but thin |
| carddemo | stance delegated -> passive | Card wrong. 25 files hold `EXEC CICS`, and CICS is not counted as a runtime |
| ripgrep | rung blind -> aware; stance passive -> delegated | Card wrong. `bool::then` (`search.rs:71`) is read as async code, and a directory depth limit as a time bound |
| spring-petclinic | rung aware -> blind; stance delegated -> passive | Card wrong. `SpringApplication.run` (`PetClinicApplication.java:33`) is not recognised as handing over control |

Accepting every arguable case would add two to rung (13) and one to stance (14). Neither would pass.

## Part 2: are the facts right?

| Sample | Right | Wrong | Unclear | Share right | Result |
|---|---|---|---|---|---|
| Function deadline status | 40 | 0 | 0 | 100% | passes, but 39 of the 40 rows are `absent` |
| Temporal verbs | 36 | 4 | 0 | 90% | passes, with no margin |
| Scarcity bounds | 33 | 7 | 0 | 82.5% | **fails** |
| Dispatch-role sites | 33 | 7 | 0 | 82.5% | **fails** |
| Wait sites | 23 | 7 | 0 | 76.7% | **fails** (all 30 eligible rows; not in any release) |
| File grade, exposed files | 24 | 16 | 0 | 60% | **fails** |
| Files graded `unexposed` | 23 | 6 | 1 | | **fails**: 6 missed waits, 3 allowed |

With 40 rows, 36 right could come from a true rate anywhere from about 77% to 96%. The deadline result says little about `carried` and `dropped`: `absent` is the easy answer and makes up 96% of the graded functions.

Common errors:

- **Limits:** "wait for ever" read as a limit (`TX_WAIT_FOREVER`, JCL `TIME=1440`), and a loop counter named `timeout`.
- **Waits:** go-redis script calls (`xxxCmd.Run`) read as processes, in 5 of the 7.
- **Dispatch:** Express `app.get('setting')` read as a request handler, in 3 of the 7.
- **Grade:** 8 files graded `blind` wait on nothing, and 7 graded `bounded` hold a wait or step with no limit. Redis calls are mostly unseen.

Two separate AI readers, who did not write the rules and were not told the Part 1 result, judged the 260 rows. The author judged a random 65 without seeing theirs and agreed on 56 (86%). Seven of the nine differences are about file grades, which shows how loosely the grade is defined. Using the author's verdict for those rows changes no result. Row by row: [verdict sheet](time_architecture_separation_verdicts_11526.csv).

## Part 3: the Apollo budgets

Four of the six recoverable budgets are found: 7 core sets, the 12-word stride, the 20-pass cap and the 5-pass cap. Two are missed:

- **VAC area size:** written as a storage reservation (`ERASE +42D`), which the reader does not treat as a bound.
- **2-second guidance cycle:** `2SECS DEC 200` is a named constant, and its use as a period is in another file.

## What follows

- The clock card and the time-blindness grade stay out of the reports (#12645).
- Fixing the rules and rerunning them on these 18 repositories would prove nothing. A new version needs new repositories.
- Scarcity bounds and dispatch roles failed too, and still appear in the reports. The rules say to hide them, or to fix them and test them on other repositories. That decision is open.

## Limits of this test

Three repositories per group can show failure, not general success. The labels, the rules and the readers are all AI-assisted work in one project. The [known weaknesses](time_architecture_separation_plan_11526.md#known-weaknesses) listed beforehand still apply.
