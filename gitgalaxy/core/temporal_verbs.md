# Language-Neutral Temporal Verbs (#11521)

Part of #11518 (the time-management axis).

The engine already lifts rich temporal and concurrency control facts for mainframe estates
(`cics_task_data` from `core/cics_tasks.py` and `job_flow_data` from `core/job_flow.py`). Read in
the abstract, those facts are not CICS- or JCL-specific: *defer work until a time, wait for an
event, serialise on a name, start detached work and collect it later, cancel deferred work, gate a
step on a prior step's outcome*. Every one of those primitives appears in Go, Java, Python,
JavaScript, and Rust under different syntax.

The `temporal_verb_data` fact channel defines the settled **seven-verb vocabulary** so a CICS
region, a JCL batch job, an Apollo AGC executive, and modern services in Go, Python, Java,
Kotlin, JavaScript/TypeScript, C/C++, C#, and Rust emit directly comparable rows without changing or losing
any existing estate-specific table (`cics_task_data`, `job_flow_data`).

## The Seven Verbs

Every row in `temporal_verb_data` carries a `verb` from this closed seven-member set:

| `verb` | Meaning | CICS / JCL | Go | Python / Java / JS-TS / C-C++ / C# / Rust | AGC Assembly |
|---|---|---|---|---|---|
| `defer` | Schedule or delay work to execute later (after a duration, at a time, or on a periodic timer). | `DELAY`, `POST`, timed `START` | `time.Sleep`, `time.After`, `time.AfterFunc`, `NewTimer`, `NewTicker`, `Tick` | `time.sleep`/`asyncio.sleep`/`threading.Timer`/`call_later`; `Thread.sleep`/`TimeUnit.sleep`/`schedule*`; `setTimeout`/`setInterval`/`setImmediate`; `sleep`/`nanosleep`/`sleep_for`; `Task.Delay`/`PeriodicTimer`; `tokio::time::sleep`/`interval` | `TC WAITLIST`, `TC TWIDDLE`, `TC LONGCALL`, `DELAYJOB`, `VARDELAY`, `FIXDELAY` |
| `await_event` | Block until a signal, channel event, condition variable, or inbound task message arrives. | `WAIT EVENT`, `WAIT EXTERNAL`, `WAITCICS`, `RETRIEVE` | `select`, `<-ch`, `Cond.Wait`, `signal.Notify*` | `asyncio.wait_for`/`Event.wait`/`select.select`; `Condition.await`/`BlockingQueue.take`; `addEventListener`/`Atomics.wait`/`Promise.race`; `pthread_cond_wait`/`epoll_wait`/`poll`/`kevent`; `WaitHandle.Wait*`/`Task.WhenAny`; `select!`/`Channel.recv`/`Condvar.wait` | `TC JOBSLEEP`, `TC JOBWAKE` (`wake`) |
| `serialise` | Acquire or release exclusive, reader/writer, or one-shot access to a named resource or critical section. | `ENQ`, `DEQ` | `Mutex`/`RWMutex` `Lock`/`Unlock`/`RLock`/`RUnlock`/`Try*`, `Once.Do`, `semaphore.*` | `Lock.acquire`/`release`, `with lock:`; `synchronized`, `Lock.lock`/`unlock`, `Semaphore.*`; `navigator.locks.request`, `Mutex.*`; `pthread_mutex_*`/`sem_*`/`std::lock_guard`/`call_once`; `lock (...)`/`Monitor.*`/`SemaphoreSlim.*`; `Mutex::lock`/`RwLock::read`/`write`/`Once::call_once` | `INHINT` (`acquire`), `RELINT` (`release`) |
| `spawn_detached` | Start asynchronous/concurrent work that runs independently of the caller's control flow. | `RUN`, `START`, `START ATTACH` | `go <call>()`, `errgroup.Go` | `asyncio.create_task`/`ensure_future`/`Thread`/`Process`/`Executor.submit`; `CompletableFuture.runAsync`/`supplyAsync`/`Executor.submit`/`new Thread`; `new Worker`/`SharedWorker`; `pthread_create`/`std::thread`/`std::jthread`/`std::async`; `Task.Run`/`StartNew`; `tokio::spawn`/`thread::spawn` | `TC FINDVAC`, `TC NOVAC`, `TC SPVAC` |
| `collect` | Reclaim, join, or release the result/lifecycle of previously spawned concurrent work. | `FETCH CHILD`, `FETCH ANY`, `FREE CHILD` | `WaitGroup.Wait`, `errgroup.Wait` | `asyncio.gather`/`wait`, `futures.wait`/`as_completed`, `Thread.join`, `Future.result`; `Future.get`/`join`, `CompletableFuture.allOf`/`anyOf`, `awaitTermination`; `Promise.all`/`allSettled`/`any`; `pthread_join`/`waitpid`/`thread.join`/`future.get`; `Task.WhenAll`/`WaitAll`/`Wait`; `join!`/`try_join!`/`JoinHandle.join`/`JoinSet.join_next` | `TC ENDOFJOB`, `TC TASKOVER` |
| `cancel` | Revoke previously deferred, scheduled, or spawned work. | `CANCEL` | context cancel func, `Timer.Stop`, `Ticker.Stop` | `Task.cancel`; `Future.cancel`/`Executor.shutdownNow`/`Thread.interrupt`; `clearTimeout`/`clearInterval`/`AbortController.abort`/`Worker.terminate`; `pthread_cancel`/`request_stop`/`timer_delete`; `CancellationTokenSource.Cancel*`; `JoinHandle.abort`/`CancellationToken.cancel` | `TC KILLTASK`, `TC WAITKIL` |
| `step_guard` | Conditionally gate execution of a step or stage on the outcome of a prior step or cancellation/deadline state. | JCL `JOB COND=`, `EXEC COND=`, `IF ... THEN / ELSE` | `ctx.Err()`, `context.Canceled`/`DeadlineExceeded`, `if err := eg.Wait()` | `except CancelledError`/`TimeoutError`, `.cancelled()`/`.is_set()`; `Thread.isInterrupted`, `catch InterruptedException`/`TimeoutException`/`CancellationException`, `Future.isCancelled`/`isDone`; `AbortSignal.aborted`/`throwIfAborted`; `stop_requested()`, `ETIMEDOUT`/`ECANCELED`/`future_status::timeout`; `ThrowIfCancellationRequested`/`IsCancellationRequested`/`OperationCanceledException`; `is_cancelled()`/`tokio::time::timeout` | `CCS NEWJOB`, `TC PRIOCHNG`, `PHASCHNG` / `2PHSCHNG` / `NEWPHASE` (`restart_point`) |

### Timed `EXEC CICS START`

`EXEC CICS START TRANSID('FOO') AFTER SECONDS(30)` performs two temporal acts in one statement: it
spawns a detached transaction (`spawn_detached`) **and** defers its execution (`defer`). Mapping it
to both rows (sharing `line`, `source_verb="START"`, `target`, `token`, and `timing`) preserves both
facts with no loss: fire-and-forget analysis sees every `START` under `spawn_detached`, and timer
analysis sees every delayed `START` under `defer`. An untimed `EXEC CICS START` emits only
`spawn_detached`.

### Apollo AGC: arguments around the call

An AGC program names the work it schedules on the line after the call and loads the delay or priority on the line
before (`core/agc_executive.py`). So `target` is the task or job (`TIG-30`), `timing` the delay as written (`5SEC`)
and `detail` the priority (`priority PRIO17`). A value that cannot be read there is left empty.

- `JOBSLEEP` and `JOBWAKE` are the two ends of one wait, as `INHINT` and `RELINT` are of `serialise`. `token` is the
  address slept on, which is the address woken; only the `JOBSLEEP` row blocks.
- `PHASCHNG` records which phase of a restart group to resume if the computer restarts, so it decides what runs next
  after a failure. It is a `step_guard` with detail `restart_point`, and `target` is the phase constant.

### Kotlin: coroutines beside `java.util.concurrent` (#12436)

| `verb` | Kotlin |
|---|---|
| `defer` | `delay`, `Thread.sleep`, `TimeUnit.X.sleep`, `schedule*` on an executor or timer, `timer` / `fixedRateTimer` |
| `await_event` | `Condition` / latch `await`, `BlockingQueue.take`, `Channel.receive*`, `select { }`, `awaitClose` |
| `serialise` | `Mutex` / `Lock` `withLock`, `lock` / `unlock` / `tryLock`, `ReadWriteLock` `read { }` / `write { }`, `synchronized(x)`, `Semaphore` `withPermit` / `acquire` / `release` |
| `spawn_detached` | `launch { }`, `async { }`, `launchIn`, `thread { }`, `Thread(..)`, `Executor.submit` / `execute`, `CompletableFuture.*Async` |
| `collect` | `Deferred.await()`, `awaitAll`, `joinAll`, `Job.join`, `Future.get`, `awaitTermination` |
| `cancel` | `Job` / scope `cancel`, `cancelAndJoin`, `cancelChildren`, `shutdownNow`, `Thread.interrupt` |
| `step_guard` | `withTimeout` / `withTimeoutOrNull` (as Rust's `tokio::time::timeout`), `isActive`, `ensureActive`, `catch` of a cancellation or timeout |

- `launch` and `async` need a block: `launcher.launch(intent)` starts an Android activity.
- `x.await()` with no arguments collects, unless `x` is a latch or a condition.
- `isActive` alone counts only in a file that names `kotlinx.coroutines`: on a user or an account it is a field.
- A file that declares its own `delay(..)` is not read as calling the coroutine one.

### Pairing Semantics (`spawn_detached` <-> `collect`, `defer` <-> `cancel`)

`spawn_detached` without a matching `collect` is fire-and-forget work with no caller waiting for
its outcome. The `token` column carries the syntactic handle that links paired operations when
available:

- **CICS:** `RUN` / `FETCH CHILD` / `FETCH ANY` / `FREE CHILD` share the `CHILD` / `ANY` token;
  `START` / `DELAY` / `POST` / `CANCEL` share the `REQID` token.
- **Go:** `WaitGroup.Wait` / `errgroup.Go` / `errgroup.Wait` carry the receiver name as `token`;
  `time.NewTimer` / `time.NewTicker` and their `.Stop()` carry the assigned variable name when
  bound; context cancellation calls carry the cancel variable name.

## Row Schema (`temporal_verb_data`)

Every language emits flat, source-ordered dicts with the same keys:

| Column (`temporal_verb_data`) | Payload key | Meaning |
|---|---|---|
| `verb` | `verb` | One of the seven canonical verbs above. |
| `source_verb` | `source_verb` | The language/platform construct that emitted the row (e.g. `RUN`, `EXEC COND`, `go`, `WaitGroup.Wait`). |
| `target` | `target` | Named entity acted upon (transid, resource, step/job name, callee, lock, channel, context, or condition). Nullable. |
| `token` | `token` | Pairing handle linking spawn/collect or defer/cancel (CICS `CHILD`/`REQID`, Go WaitGroup/errgroup/timer/cancel var). Nullable. |
| `timing` | `timing` | Timing/delay expression as written (CICS `INTERVAL(...)` / `AFTER SECONDS(...)`, Go `5 * time.Second`). Nullable. |
| `detail` | `detail` | Concise qualifier: lock direction (`acquire` / `release` / `acquire_read` / `release_read` / `once`), JCL condition text, or CICS attributes/channel. Nullable. |
| `line_number` | `line` | 1-based source line number. |

## Deliberate Exclusions

To keep the seven verbs sharp and cross-language comparable, the following constructs are
**explicitly excluded** from `temporal_verb_data`:

1. **Go's `defer` statement (`defer f.Close()`).** Despite the keyword spelling, Go's `defer`
   schedules scope-exit cleanup at function return, not time-delayed or timer-driven execution.
   (Note: `defer cancel()` *does* emit `cancel` because of `cancel()`, not because of `defer`.)
2. **Ordinary error checks (`if err != nil`, COBOL `IF RESP NOT = DFHRESP(NORMAL)`).** Local error
   handling is not a temporal or pipeline `step_guard`. Only stage/cancellation guards (JCL
   `COND`/`IF`, Go `ctx.Err()`, `context.Canceled`/`DeadlineExceeded` checks, and `errgroup.Wait()`
   stage gates) emit `step_guard`.
3. **Bare wall-clock reads (`time.Now()`, `EXEC CICS ASKTIME`, `ACCEPT ... FROM TIME`).** Reading
   the clock does not defer, wait, serialise, spawn, collect, cancel, or guard execution.
4. **Queue/messaging I/O and channel sends (`mq_calls`, `WRITEQ`/`READQ`, `ch <- v`).** Data
   movement and queue operations live in `mq_call_data` / `cics_resource_data`. Channel *receives*
   (`<-ch`) emit `await_event`; channel sends (`ch <- v`) and channel type declarations (`chan<- T`,
   `<-chan T`) do not.
5. **Transaction syncpoints (`SYNCPOINT`, `COMMIT`, `ROLLBACK`).** Unit-of-work durability
   boundaries live in `uow_handler_data`.
6. **Numeric capacity/duration bounds (`make(chan T, 64)`, `context.WithTimeout(ctx, 5*time.Second)`
   duration literals).** Capacity and timeout magnitudes live in `scarcity_bound_data` (#11519).
   `context.WithTimeout` itself establishes a deadline bound; its returned `cancel` call emits
   `cancel`.
7. **Child-side bookkeeping (`wg.Add(1)`, `wg.Done()`).** `collect` records the parent's join or
   reclaim site (`wg.Wait()`, `errgroup.Wait()`, `FETCH CHILD`, `FREE CHILD`), not child-side
   counter increments or completion signals.
8. **Ambiguous non-temporal method names (`.Reset()`, `.Do()`, `.Stop()`, `.Wait()` on arbitrary
   receivers).** `bytes.Buffer.Reset()`, `http.Client.Do()`, `http.Server.Stop()`, and unrelated
   `.Wait()` calls are excluded. Go only matches `.Do()` on `sync.Once`-typed or `once`-named
   receivers, `.Stop()` on timer/ticker receivers, and `.Wait()` on `WaitGroup`, `errgroup`, or
   `sync.Cond` receivers.
9. **External schedulers and out-of-repo config (CA-7, TWS, Control-M, Kubernetes CronJobs,
   systemd timers).** Static analysis only sees what is in the repository; external scheduling
   remains out of scope, as in `core/job_flow.py`.

## Honest Limits

Per #11518: static extraction sees syntactic temporal verbs, not runtime scheduling behaviour. A
file with `time.Sleep(d)` shows a `defer` verb with symbolic timing `d`, not the actual millisecond
value; a framework-hosted service may delegate its timers and goroutines to its runtime rather than
writing them in application source. Scoring and rollup over `temporal_verb_data` are out of scope
for #11521 and belong to downstream issues (#11522–#11525).
