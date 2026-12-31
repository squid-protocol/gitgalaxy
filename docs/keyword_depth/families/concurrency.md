<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `concurrency`

Child issue #12199 (epic #12170). Contract status `declared`; doc `docs/resource_family_contracts.md`.

> A site that starts, schedules, awaits or hands off work to run concurrently with its caller -- an async or await keyword, a task, thread, goroutine or promise constructor, an executor or timer submission -- in its own keyword or call form

Owner rulings:

- 2026-12-11 (#8863): waiting on other work with no time limit (Go wg.Wait(), a thread join, await) is concurrency, not thread_sleeps.
- 2026-12-11 (#8863): a timer call (setTimeout, setInterval) is both concurrency and thread_sleeps -- a deliberate dual.
- 2026-12-11 (#8863): a debounce or throttle wrapper is not a site on the line that wraps; the delay happens later.
- 2026-12-26 (#12170): a plain channel send or receive (Go ch <- x, <-ch; Rust recv()) is not a site: it passes data between tasks that already run. Go select is one.
- 2026-12-29 (#12170): EXEC CICS ENQ and DEQ are sync_locks' alone, not concurrency sites: they serialize on a resource and start, await or hand off no work.

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 104/116 (89%) | 66/116 (56%) | #12178 |
| 2026-12-29 | hidden | claude-opus | 8/8 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 230/240 (95%) | 138/240 (57%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 8/9 | 0/3 | 13 | 12 | 18 | 7 | 1 |
| acs | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 9/9 | 2/2 | 13 | 11 | 18 | 6 | 7 |
| agc_assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| cobol | 2 | V4~ | 7/9 | 0/4 | 26 | 24 | 35 | 15 | 3 |
| cpp | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| crystal | 3 | V4~ | 5/5 | 0/2 | 10 | 7 | 11 | 6 | 0 |
| csharp | 1 | V4~ | family | - | 14 | 14 | 18 | 10 | 0 |
| dart | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| db2_sql | 2 | V4~ | 1/2 | 0/4 | 5 | 6 | 3 | 8 | 1 |
| dockerfile | 3 | V3~ | - | - | 7 | 0 | 3 | 4 | 0 |
| elixir | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| fortran | 3 | V4~ | 6/7 | 1/3 | 12 | 10 | 15 | 7 | 5 |
| fsharp | 3 | V4~ | 9/10 | 0/2 | 14 | 12 | 20 | 6 | 1 |
| go | 1 | V4~ | family | - | 13 | 12 | 15 | 10 | 2 |
| groovy | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| haskell | 3 | V4~ | 4/4 | 0/1 | 12 | 5 | 12 | 5 | 0 |
| hcl | 3 | V0 | - | - | 4 | 0 | 0 | 4 | 0 |
| hlasm | 2 | V4~ | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 1 |
| html | 3 | V3~ | - | - | 14 | 0 | 10 | 4 | 0 |
| java | 1 | V4~ | family | - | 14 | 14 | 17 | 11 | 0 |
| javascript | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| julia | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| kotlin | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| livecode | 3 | V4~ | 4/4 | 0/3 | 9 | 7 | 9 | 7 | 1 |
| lua | 3 | V4~ | 6/6 | 0/2 | 10 | 8 | 12 | 6 | 0 |
| makefile | 3 | V3~ | - | - | 7 | 0 | 3 | 4 | 0 |
| matlab | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| nim | 3 | V4~ | 8/9 | 0/2 | 13 | 11 | 18 | 6 | 1 |
| objective-c | 3 | V4~ | 9/9 | 1/2 | 14 | 11 | 19 | 6 | 2 |
| ocaml | 3 | V4~ | 6/6 | 2/3 | 10 | 9 | 12 | 7 | 2 |
| perl | 3 | V4~ | 6/6 | 1/4 | 12 | 10 | 14 | 8 | 1 |
| php | 1 | V4~ | family | - | 13 | 12 | 17 | 8 | 0 |
| pli | 2 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| postgresql | 3 | V4~ | 3/3 | 0/3 | 8 | 6 | 7 | 7 | 0 |
| powershell | 3 | V4~ | 7/8 | 0/2 | 14 | 10 | 18 | 6 | 1 |
| python | 1 | V4~ | family | - | 14 | 14 | 18 | 10 | 0 |
| r | 3 | V4~ | 9/9 | 0/2 | 11 | 11 | 16 | 6 | 0 |
| ruby | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| rust | 1 | V4~ | family | - | 14 | 14 | 19 | 9 | 0 |
| scala | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| scheme | 3 | V4~ | 9/9 | 0/2 | 14 | 11 | 19 | 6 | 0 |
| shell | 3 | V4~ | 4/4 | 0/2 | 10 | 6 | 10 | 6 | 0 |
| swift | 1 | V4~ | family | - | 14 | 14 | 20 | 8 | 0 |
| tcl | 3 | V4~ | 6/6 | 0/3 | 12 | 9 | 14 | 7 | 0 |
| typescript | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| yaml | 3 | V3~ | - | - | 6 | 0 | 2 | 4 | 1 |
| zig | 3 | V4~ | 4/4 | 0/2 | 11 | 6 | 11 | 6 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| async_await | . | 2 | 6 | . | . | 6 | 4 | 1 | 7 | . | 5 | 4 |
| channel_or_parallel | 2 | 3 | 2 | 6 | 2 | . | 2 | 2 | 1 | 5 | 4 | 1 |
| executor | 5 | 3 | 2 | 2 | 4 | 2 | 4 | 2 | 2 | 4 | 3 | 3 |
| join | 4 | 3 | 4 | 2 | 4 | 2 | 3 | 2 | 3 | 2 | 3 | 2 |
| other | 7 | 6 | 6 | 5 | 5 | 4 | 5 | 6 | 4 | 6 | 6 | 6 |
| task | 1 | 4 | 2 | 1 | 3 | 5 | 5 | 7 | 5 | 6 | 2 | 6 |
| thread | 4 | 4 | 2 | 2 | 4 | 3 | 2 | . | 2 | 2 | 2 | 1 |
| timer | 5 | 3 | 4 | 7 | 6 | 6 | 3 | 5 | 4 | 3 | 3 | 5 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-concurrency-first-01` | first | thread | POSIX pthread_create thread spawn | counted |
| `c-concurrency-first-02` | first | join | POSIX pthread_join wait | counted |
| `c-concurrency-first-03` | first | thread | C11 thrd_create thread spawn | counted |
| `c-concurrency-first-04` | first | join | C11 thrd_join wait | counted |
| `c-concurrency-first-05` | first | timer | POSIX timer_settime schedule | counted |
| `c-concurrency-first-06` | first | task | POSIX aio_read async I/O | counted |
| `c-concurrency-first-07` | first | channel_or_parallel | OpenMP parallel for directive | counted |
| `c-concurrency-first-08` | first | executor | libuv uv_queue_work threadpool | counted |
| `c-concurrency-first-09` | first | timer | libuv uv_timer_start callback | counted |
| `c-concurrency-first-10` | first | executor | GLib g_thread_pool_push | counted |
| `c-concurrency-first-11` | first | other | pthread_mutex_lock acquisition | left alone |
| `c-concurrency-first-12` | first | other | C11 atomic_fetch_add_explicit | left alone |
| `c-concurrency-first-13` | first | other | nanosleep blocking sleep | left alone |
| `c-concurrency-first-14` | first | other | system external command | left alone |
| `c-concurrency-holdout-01` | holdout | thread | pthread_create thread launch | counted |
| `c-concurrency-holdout-02` | holdout | join | pthread_join | counted |
| `c-concurrency-holdout-03` | holdout | thread | C11 thrd_create | counted |
| `c-concurrency-holdout-04` | holdout | join | C11 thrd_join | counted |
| `c-concurrency-holdout-05` | holdout | channel_or_parallel | OpenMP parallel for | counted |
| `c-concurrency-holdout-06` | holdout | executor | libuv uv_queue_work | counted |
| `c-concurrency-holdout-07` | holdout | timer | libuv uv_timer_start | counted |
| `c-concurrency-holdout-08` | holdout | timer | GLib g_timeout_add | counted |
| `c-concurrency-holdout-09` | holdout | executor | GLib g_thread_pool_push | counted |
| `c-concurrency-holdout-10` | holdout | executor | libdispatch dispatch_async_f | counted |
| `c-concurrency-holdout-11` | holdout | other | pthread_mutex_lock | left alone |
| `c-concurrency-holdout-12` | holdout | timer | POSIX nanosleep | left alone |
| `c-concurrency-holdout-13` | holdout | other | C11 atomic_fetch_add | left alone |
| `c-concurrency-holdout-14` | holdout | other | posix_spawn external program | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-concurrency-first-01` | first | thread | std::thread constructor | counted |
| `cpp-concurrency-first-02` | first | thread | std::jthread constructor | counted |
| `cpp-concurrency-first-03` | first | task | std::async task launch | counted |
| `cpp-concurrency-first-04` | first | async_await | C++20 co_await expression | counted |
| `cpp-concurrency-first-05` | first | join | std::thread::join wait | counted |
| `cpp-concurrency-first-06` | first | join | std::future::get wait | counted |
| `cpp-concurrency-first-07` | first | task | std::packaged_task constructor | counted |
| `cpp-concurrency-first-08` | first | channel_or_parallel | std::execution::par parallel algorithm | counted |
| `cpp-concurrency-first-09` | first | executor | Boost.Asio post executor submission | counted |
| `cpp-concurrency-first-10` | first | timer | Qt QTimer::singleShot callback timer | counted |
| `cpp-concurrency-first-11` | first | other | std::lock_guard mutex lock | left alone |
| `cpp-concurrency-first-12` | first | other | std::atomic fetch_add | left alone |
| `cpp-concurrency-first-13` | first | other | std::this_thread::sleep_for blocking sleep | left alone |
| `cpp-concurrency-first-14` | first | other | std::future parameter type | left alone |
| `cpp-concurrency-holdout-01` | holdout | thread | std::thread launch | counted |
| `cpp-concurrency-holdout-02` | holdout | thread | std::jthread launch | counted |
| `cpp-concurrency-holdout-03` | holdout | task | std::async task | counted |
| `cpp-concurrency-holdout-04` | holdout | async_await | co_await expression | counted |
| `cpp-concurrency-holdout-05` | holdout | join | std::thread join | counted |
| `cpp-concurrency-holdout-06` | holdout | channel_or_parallel | parallel std::for_each | counted |
| `cpp-concurrency-holdout-07` | holdout | executor | Boost.Asio post to executor | counted |
| `cpp-concurrency-holdout-08` | holdout | timer | Qt QTimer::singleShot | counted |
| `cpp-concurrency-holdout-09` | holdout | executor | QtConcurrent::run | counted |
| `cpp-concurrency-holdout-10` | holdout | channel_or_parallel | TBB parallel_for | counted |
| `cpp-concurrency-holdout-11` | holdout | other | std::lock_guard mutex lock | left alone |
| `cpp-concurrency-holdout-12` | holdout | timer | std::this_thread::sleep_for | left alone |
| `cpp-concurrency-holdout-13` | holdout | other | std::atomic fetch_add | left alone |
| `cpp-concurrency-holdout-14` | holdout | task | std::future parameter type | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-concurrency-first-01` | first | async_await | async method declaration | counted |
| `csharp-concurrency-first-02` | first | async_await | await expression | counted |
| `csharp-concurrency-first-03` | first | async_await | await foreach loop | counted |
| `csharp-concurrency-first-04` | first | task | Task.Run | counted |
| `csharp-concurrency-first-05` | first | thread | Thread constructor | counted |
| `csharp-concurrency-first-06` | first | executor | ThreadPool.QueueUserWorkItem | counted |
| `csharp-concurrency-first-07` | first | timer | System.Threading.Timer | counted |
| `csharp-concurrency-first-08` | first | join | Task.WhenAll | counted |
| `csharp-concurrency-first-09` | first | join | Thread.Join | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `csharp-concurrency-first-10` | first | channel_or_parallel | Parallel.ForEach | counted |
| `csharp-concurrency-first-11` | first | other | lock statement | left alone |
| `csharp-concurrency-first-12` | first | other | Interlocked.Increment atomic | left alone |
| `csharp-concurrency-first-13` | first | timer | Thread.Sleep blocking pause | left alone |
| `csharp-concurrency-first-14` | first | other | Process.Start external process | left alone |
| `csharp-concurrency-holdout-01` | holdout | async_await | async method declaration | counted |
| `csharp-concurrency-holdout-02` | holdout | async_await | await expression | counted |
| `csharp-concurrency-holdout-03` | holdout | async_await | await foreach loop | counted |
| `csharp-concurrency-holdout-04` | holdout | task | Task.Run background task | counted |
| `csharp-concurrency-holdout-05` | holdout | join | Task.WhenAll combinator | counted |
| `csharp-concurrency-holdout-06` | holdout | thread | new Thread constructor | counted |
| `csharp-concurrency-holdout-07` | holdout | join | Thread.Join wait | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `csharp-concurrency-holdout-08` | holdout | executor | ThreadPool.QueueUserWorkItem | counted |
| `csharp-concurrency-holdout-09` | holdout | timer | System.Threading.Timer callback timer | counted |
| `csharp-concurrency-holdout-10` | holdout | channel_or_parallel | Parallel.ForEach loop | counted |
| `csharp-concurrency-holdout-11` | holdout | other | lock statement | left alone |
| `csharp-concurrency-holdout-12` | holdout | other | Interlocked.Increment atomic op | left alone |
| `csharp-concurrency-holdout-13` | holdout | timer | blocking Thread.Sleep | left alone |
| `csharp-concurrency-holdout-14` | holdout | other | Process.Start external program | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-concurrency-first-01` | first | thread | go statement goroutine | counted |
| `go-concurrency-first-02` | first | join | sync.WaitGroup.Wait | missed |
| `go-concurrency-first-03` | first | timer | time.AfterFunc callback timer | counted |
| `go-concurrency-first-04` | first | timer | time.NewTicker | counted |
| `go-concurrency-first-05` | first | timer | time.NewTimer | counted |
| `go-concurrency-first-06` | first | channel_or_parallel | channel send handoff | left alone (ruled: a plain channel send or receive is not a site (owner 2026-12-26)) |
| `go-concurrency-first-07` | first | channel_or_parallel | channel receive wait | left alone (ruled: a plain channel send or receive is not a site (owner 2026-12-26)) |
| `go-concurrency-first-08` | first | channel_or_parallel | select statement | counted |
| `go-concurrency-first-09` | first | executor | errgroup.Group.Go | counted |
| `go-concurrency-first-10` | first | other | sync.Mutex Lock/Unlock | left alone |
| `go-concurrency-first-11` | first | other | atomic.AddInt64 | left alone |
| `go-concurrency-first-12` | first | timer | time.Sleep blocking pause | left alone |
| `go-concurrency-first-13` | first | other | exec.Command external process | left alone |
| `go-concurrency-holdout-01` | holdout | thread | go goroutine statement | counted |
| `go-concurrency-holdout-02` | holdout | channel_or_parallel | select statement | counted |
| `go-concurrency-holdout-03` | holdout | join | sync.WaitGroup.Wait | missed |
| `go-concurrency-holdout-04` | holdout | timer | time.AfterFunc callback timer | counted |
| `go-concurrency-holdout-05` | holdout | timer | time.NewTicker periodic timer | counted |
| `go-concurrency-holdout-06` | holdout | task | context.AfterFunc async callback | counted |
| `go-concurrency-holdout-07` | holdout | executor | errgroup.Group.Go task launch | counted |
| `go-concurrency-holdout-08` | holdout | channel_or_parallel | singleflight.Group.DoChan | counted |
| `go-concurrency-holdout-09` | holdout | channel_or_parallel | plain channel send | left alone |
| `go-concurrency-holdout-10` | holdout | other | sync.Mutex.Lock | left alone |
| `go-concurrency-holdout-11` | holdout | timer | blocking time.Sleep | left alone |
| `go-concurrency-holdout-12` | holdout | other | exec.Command external process | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-concurrency-first-01` | first | thread | Thread constructor | counted |
| `java-concurrency-first-02` | first | thread | Thread.startVirtualThread | counted |
| `java-concurrency-first-03` | first | executor | ExecutorService.submit | counted |
| `java-concurrency-first-04` | first | executor | Executor.execute | counted |
| `java-concurrency-first-05` | first | task | CompletableFuture.supplyAsync | counted |
| `java-concurrency-first-06` | first | timer | ScheduledExecutorService.scheduleAtFixedRate | counted |
| `java-concurrency-first-07` | first | timer | java.util.Timer.schedule | counted |
| `java-concurrency-first-08` | first | join | Thread.join | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `java-concurrency-first-09` | first | join | Future.get wait | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `java-concurrency-first-10` | first | channel_or_parallel | Collection.parallelStream | counted |
| `java-concurrency-first-11` | first | other | ReentrantLock lock/unlock | left alone |
| `java-concurrency-first-12` | first | other | AtomicLong.incrementAndGet | left alone |
| `java-concurrency-first-13` | first | timer | Thread.sleep blocking pause | left alone |
| `java-concurrency-first-14` | first | other | ProcessBuilder.start external process | left alone |
| `java-concurrency-holdout-01` | holdout | thread | new Thread constructor | counted |
| `java-concurrency-holdout-02` | holdout | thread | Thread.startVirtualThread | counted |
| `java-concurrency-holdout-03` | holdout | executor | ExecutorService.submit | counted |
| `java-concurrency-holdout-04` | holdout | executor | Executor.execute | counted |
| `java-concurrency-holdout-05` | holdout | task | CompletableFuture.supplyAsync | counted |
| `java-concurrency-holdout-06` | holdout | timer | ScheduledExecutorService.scheduleAtFixedRate | counted |
| `java-concurrency-holdout-07` | holdout | timer | java.util.Timer.schedule | counted |
| `java-concurrency-holdout-08` | holdout | join | Thread.join wait | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `java-concurrency-holdout-09` | holdout | join | CompletableFuture.allOf | counted |
| `java-concurrency-holdout-10` | holdout | channel_or_parallel | Stream.parallelStream | counted |
| `java-concurrency-holdout-11` | holdout | other | ReentrantLock acquisition | left alone |
| `java-concurrency-holdout-12` | holdout | timer | blocking Thread.sleep | left alone |
| `java-concurrency-holdout-13` | holdout | other | ProcessBuilder external process | left alone |
| `java-concurrency-holdout-14` | holdout | task | CompletableFuture parameter type | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-concurrency-first-01` | first | async_await | async function declaration | counted |
| `javascript-concurrency-first-02` | first | async_await | await expression | counted |
| `javascript-concurrency-first-03` | first | async_await | for await...of loop | counted |
| `javascript-concurrency-first-04` | first | task | Promise constructor | counted |
| `javascript-concurrency-first-05` | first | join | Promise.all | counted |
| `javascript-concurrency-first-06` | first | timer | setTimeout | counted |
| `javascript-concurrency-first-07` | first | timer | setInterval | counted |
| `javascript-concurrency-first-08` | first | task | queueMicrotask | counted |
| `javascript-concurrency-first-09` | first | task | setImmediate | counted |
| `javascript-concurrency-first-10` | first | thread | Worker constructor | counted |
| `javascript-concurrency-first-11` | first | other | Atomics.add atomic operation | left alone |
| `javascript-concurrency-first-12` | first | other | child_process.execFileSync | left alone |
| `javascript-concurrency-first-13` | first | timer | clearTimeout cancellation | left alone |
| `javascript-concurrency-first-14` | first | task | Promise instanceof check | left alone |
| `javascript-concurrency-holdout-01` | holdout | async_await | async function declaration | counted |
| `javascript-concurrency-holdout-02` | holdout | async_await | await expression | counted |
| `javascript-concurrency-holdout-03` | holdout | async_await | for await loop | counted |
| `javascript-concurrency-holdout-04` | holdout | task | new Promise constructor | counted |
| `javascript-concurrency-holdout-05` | holdout | join | Promise.all combinator | counted |
| `javascript-concurrency-holdout-06` | holdout | timer | setTimeout callback timer | counted |
| `javascript-concurrency-holdout-07` | holdout | timer | setInterval periodic timer | counted |
| `javascript-concurrency-holdout-08` | holdout | executor | queueMicrotask scheduling | counted |
| `javascript-concurrency-holdout-09` | holdout | thread | Worker thread constructor | counted |
| `javascript-concurrency-holdout-10` | holdout | executor | Node setImmediate scheduling | counted |
| `javascript-concurrency-holdout-11` | holdout | other | Atomics.add operation | left alone |
| `javascript-concurrency-holdout-12` | holdout | other | child_process.spawn subprocess | left alone |
| `javascript-concurrency-holdout-13` | holdout | thread | Worker type import | left alone |
| `javascript-concurrency-holdout-14` | holdout | timer | clearTimeout cancellation | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-concurrency-first-01` | first | thread | kotlin.concurrent.thread spawn | counted |
| `kotlin-concurrency-first-02` | first | join | Thread join wait | counted |
| `kotlin-concurrency-first-03` | first | task | CoroutineScope launch | counted |
| `kotlin-concurrency-first-04` | first | async_await | CoroutineScope async builder | counted |
| `kotlin-concurrency-first-05` | first | async_await | Deferred await call | counted |
| `kotlin-concurrency-first-06` | first | join | coroutines awaitAll join | counted |
| `kotlin-concurrency-first-07` | first | executor | coroutines withContext dispatcher switch | counted |
| `kotlin-concurrency-first-08` | first | executor | ExecutorService submit task | counted |
| `kotlin-concurrency-first-09` | first | timer | ScheduledExecutorService schedule timer | counted |
| `kotlin-concurrency-first-10` | first | task | CompletableFuture supplyAsync task | counted |
| `kotlin-concurrency-first-11` | first | other | Mutex withLock acquisition | left alone |
| `kotlin-concurrency-first-12` | first | other | Thread.sleep blocking call | left alone |
| `kotlin-concurrency-first-13` | first | other | ProcessBuilder external process | left alone |
| `kotlin-concurrency-first-14` | first | other | Deferred and CompletableFuture parameter types | left alone |
| `kotlin-concurrency-holdout-01` | holdout | task | CoroutineScope.launch | counted |
| `kotlin-concurrency-holdout-02` | holdout | async_await | CoroutineScope.async | counted |
| `kotlin-concurrency-holdout-03` | holdout | async_await | Deferred.await | counted |
| `kotlin-concurrency-holdout-04` | holdout | executor | withContext dispatcher handoff | counted |
| `kotlin-concurrency-holdout-05` | holdout | join | Job.join | counted |
| `kotlin-concurrency-holdout-06` | holdout | channel_or_parallel | kotlinx.coroutines select | counted |
| `kotlin-concurrency-holdout-07` | holdout | thread | kotlin.concurrent.thread | counted |
| `kotlin-concurrency-holdout-08` | holdout | timer | kotlin.concurrent.fixedRateTimer | counted |
| `kotlin-concurrency-holdout-09` | holdout | executor | ExecutorService.submit | counted |
| `kotlin-concurrency-holdout-10` | holdout | task | CompletableFuture.supplyAsync | counted |
| `kotlin-concurrency-holdout-11` | holdout | other | synchronized lock block | left alone |
| `kotlin-concurrency-holdout-12` | holdout | timer | Thread.sleep | left alone |
| `kotlin-concurrency-holdout-13` | holdout | channel_or_parallel | Channel.send | left alone |
| `kotlin-concurrency-holdout-14` | holdout | task | Deferred parameter type | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-concurrency-first-01` | first | executor | Laravel queued job dispatch | counted |
| `php-concurrency-first-02` | first | channel_or_parallel | Laravel Http::pool concurrent requests | counted |
| `php-concurrency-first-03` | first | task | Swoole coroutine creation | counted |
| `php-concurrency-first-04` | first | timer | Swoole Timer::after callback | counted |
| `php-concurrency-first-05` | first | timer | ReactPHP Loop::addPeriodicTimer | counted |
| `php-concurrency-first-06` | first | task | ReactPHP Promise constructor | counted |
| `php-concurrency-first-07` | first | task | AMPHP Amp\async task spawn | counted |
| `php-concurrency-first-08` | first | async_await | AMPHP Future::await call | counted |
| `php-concurrency-first-09` | first | join | AMPHP awaitAll join | counted |
| `php-concurrency-first-10` | first | other | usleep blocking sleep | left alone |
| `php-concurrency-first-11` | first | other | proc_open external process | left alone |
| `php-concurrency-first-12` | first | other | sem_acquire semaphore acquisition | left alone |
| `php-concurrency-first-13` | first | other | PromiseInterface parameter type | left alone |
| `php-concurrency-holdout-01` | holdout | task | Fiber::start | counted |
| `php-concurrency-holdout-02` | holdout | channel_or_parallel | curl_multi_exec concurrent requests | counted |
| `php-concurrency-holdout-03` | holdout | executor | Laravel Job::dispatch | counted |
| `php-concurrency-holdout-04` | holdout | task | Swoole Coroutine::create | counted |
| `php-concurrency-holdout-05` | holdout | timer | Swoole Timer::after | counted |
| `php-concurrency-holdout-06` | holdout | task | Amp async coroutine | counted |
| `php-concurrency-holdout-07` | holdout | join | Amp Future await | counted |
| `php-concurrency-holdout-08` | holdout | timer | ReactPHP Loop::addTimer | counted |
| `php-concurrency-holdout-09` | holdout | timer | usleep blocking wait | left alone |
| `php-concurrency-holdout-10` | holdout | other | shell_exec external command | left alone |
| `php-concurrency-holdout-11` | holdout | other | flock file lock | left alone |
| `php-concurrency-holdout-12` | holdout | task | PromiseInterface parameter type | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-concurrency-first-01` | first | async_await | async def declaration | counted |
| `python-concurrency-first-02` | first | async_await | await expression | counted |
| `python-concurrency-first-03` | first | async_await | async for loop | counted |
| `python-concurrency-first-04` | first | async_await | async with statement | counted |
| `python-concurrency-first-05` | first | task | asyncio.create_task | counted |
| `python-concurrency-first-06` | first | task | asyncio.gather | counted |
| `python-concurrency-first-07` | first | thread | threading.Thread constructor | counted |
| `python-concurrency-first-08` | first | timer | threading.Timer | counted |
| `python-concurrency-first-09` | first | executor | Executor.submit | counted |
| `python-concurrency-first-10` | first | join | Thread.join | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `python-concurrency-first-11` | first | other | lock context manager | left alone |
| `python-concurrency-first-12` | first | timer | time.sleep blocking pause | left alone |
| `python-concurrency-first-13` | first | other | subprocess.run external command | left alone |
| `python-concurrency-first-14` | first | task | Task type annotation | left alone |
| `python-concurrency-holdout-01` | holdout | async_await | async def coroutine declaration | counted |
| `python-concurrency-holdout-02` | holdout | async_await | await expression | counted |
| `python-concurrency-holdout-03` | holdout | async_await | async for loop | counted |
| `python-concurrency-holdout-04` | holdout | task | asyncio.create_task scheduling | counted |
| `python-concurrency-holdout-05` | holdout | channel_or_parallel | asyncio.gather concurrent tasks | counted |
| `python-concurrency-holdout-06` | holdout | thread | threading.Thread constructor | counted |
| `python-concurrency-holdout-07` | holdout | join | Thread.join wait | left alone (ruled: a wait with a time limit is `thread_sleeps`', not concurrency (2026-12-11)) |
| `python-concurrency-holdout-08` | holdout | executor | ThreadPoolExecutor.submit | counted |
| `python-concurrency-holdout-09` | holdout | timer | asyncio loop.call_later timer | counted |
| `python-concurrency-holdout-10` | holdout | join | concurrent.futures.wait | counted |
| `python-concurrency-holdout-11` | holdout | other | lock context manager | left alone |
| `python-concurrency-holdout-12` | holdout | timer | blocking time.sleep | left alone |
| `python-concurrency-holdout-13` | holdout | other | subprocess execution | left alone |
| `python-concurrency-holdout-14` | holdout | task | asyncio.Task parameter type annotation | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-concurrency-first-01` | first | thread | Thread.new spawn | counted |
| `ruby-concurrency-first-02` | first | join | Thread#join wait | counted |
| `ruby-concurrency-first-03` | first | channel_or_parallel | Ractor.new actor spawn | counted |
| `ruby-concurrency-first-04` | first | task | Fiber.schedule non-blocking task | counted |
| `ruby-concurrency-first-05` | first | executor | ActiveJob perform_later enqueue | counted |
| `ruby-concurrency-first-06` | first | task | Concurrent::Promises.future task | counted |
| `ruby-concurrency-first-07` | first | executor | concurrent-ruby executor post | counted |
| `ruby-concurrency-first-08` | first | timer | Concurrent::ScheduledTask.execute timer | counted |
| `ruby-concurrency-first-09` | first | task | Async gem task block | counted |
| `ruby-concurrency-first-10` | first | channel_or_parallel | Parallel.each threaded loop | counted |
| `ruby-concurrency-first-11` | first | other | Mutex synchronize lock | left alone |
| `ruby-concurrency-first-12` | first | other | Kernel sleep blocking call | left alone |
| `ruby-concurrency-first-13` | first | other | Process.spawn external command | left alone |
| `ruby-concurrency-first-14` | first | other | Concurrent::Semaphore acquire | left alone |
| `ruby-concurrency-holdout-01` | holdout | thread | Thread.new spawn | counted |
| `ruby-concurrency-holdout-02` | holdout | join | Thread#join | counted |
| `ruby-concurrency-holdout-03` | holdout | channel_or_parallel | Ractor.new actor | counted |
| `ruby-concurrency-holdout-04` | holdout | task | Fiber.schedule | counted |
| `ruby-concurrency-holdout-05` | holdout | task | Concurrent::Promises.future | counted |
| `ruby-concurrency-holdout-06` | holdout | executor | Concurrent thread pool post | counted |
| `ruby-concurrency-holdout-07` | holdout | timer | Concurrent::ScheduledTask.execute | counted |
| `ruby-concurrency-holdout-08` | holdout | task | Async gem task block | counted |
| `ruby-concurrency-holdout-09` | holdout | executor | ActiveJob perform_later | counted |
| `ruby-concurrency-holdout-10` | holdout | channel_or_parallel | Parallel.each threads | counted |
| `ruby-concurrency-holdout-11` | holdout | other | Mutex#synchronize lock | left alone |
| `ruby-concurrency-holdout-12` | holdout | timer | Kernel#sleep | left alone |
| `ruby-concurrency-holdout-13` | holdout | other | Process.spawn external program | left alone |
| `ruby-concurrency-holdout-14` | holdout | channel_or_parallel | Queue#push | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-concurrency-first-01` | first | async_await | async fn declaration | counted |
| `rust-concurrency-first-02` | first | async_await | .await expression | counted |
| `rust-concurrency-first-03` | first | async_await | async move block | counted |
| `rust-concurrency-first-04` | first | thread | std::thread::spawn | counted |
| `rust-concurrency-first-05` | first | join | JoinHandle::join | counted |
| `rust-concurrency-first-06` | first | channel_or_parallel | mpsc Receiver::recv | left alone (ruled: a plain channel send or receive is not a site (owner 2026-12-26)) |
| `rust-concurrency-first-07` | first | task | tokio::spawn | counted |
| `rust-concurrency-first-08` | first | executor | tokio::task::spawn_blocking | counted |
| `rust-concurrency-first-09` | first | timer | tokio::time::interval | counted |
| `rust-concurrency-first-10` | first | channel_or_parallel | rayon par_iter | counted |
| `rust-concurrency-first-11` | first | other | Mutex::lock | left alone |
| `rust-concurrency-first-12` | first | other | AtomicUsize::fetch_add | left alone |
| `rust-concurrency-first-13` | first | timer | std::thread::sleep blocking pause | left alone |
| `rust-concurrency-first-14` | first | other | process::Command external program | left alone |
| `rust-concurrency-holdout-01` | holdout | async_await | async fn declaration | counted |
| `rust-concurrency-holdout-02` | holdout | async_await | postfix .await expression | counted |
| `rust-concurrency-holdout-03` | holdout | thread | std::thread::spawn | counted |
| `rust-concurrency-holdout-04` | holdout | join | JoinHandle::join | counted |
| `rust-concurrency-holdout-05` | holdout | task | tokio::spawn task | counted |
| `rust-concurrency-holdout-06` | holdout | executor | tokio::task::spawn_blocking | counted |
| `rust-concurrency-holdout-07` | holdout | channel_or_parallel | tokio::select! macro | counted |
| `rust-concurrency-holdout-08` | holdout | join | tokio::join! macro | counted |
| `rust-concurrency-holdout-09` | holdout | channel_or_parallel | rayon par_iter parallel iterator | counted |
| `rust-concurrency-holdout-10` | holdout | executor | rayon::spawn pool submission | counted |
| `rust-concurrency-holdout-11` | holdout | other | Mutex::lock acquisition | left alone |
| `rust-concurrency-holdout-12` | holdout | other | atomic fetch_add operation | left alone |
| `rust-concurrency-holdout-13` | holdout | timer | blocking thread::sleep | left alone |
| `rust-concurrency-holdout-14` | holdout | other | std::process::Command subprocess | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-concurrency-first-01` | first | async_await | Swift await expression | counted |
| `swift-concurrency-first-02` | first | async_await | Swift async let binding | counted |
| `swift-concurrency-first-03` | first | task | Swift Task initializer | counted |
| `swift-concurrency-first-04` | first | task | Task.detached spawn | counted |
| `swift-concurrency-first-05` | first | task | TaskGroup addTask spawn | counted |
| `swift-concurrency-first-06` | first | executor | DispatchQueue async submission | counted |
| `swift-concurrency-first-07` | first | timer | DispatchQueue asyncAfter timer | counted |
| `swift-concurrency-first-08` | first | timer | Foundation Timer.scheduledTimer | counted |
| `swift-concurrency-first-09` | first | executor | OperationQueue addOperation | counted |
| `swift-concurrency-first-10` | first | join | DispatchGroup wait join | counted |
| `swift-concurrency-first-11` | first | other | NSLock lock acquisition | left alone |
| `swift-concurrency-first-12` | first | other | Thread.sleep blocking sleep | left alone |
| `swift-concurrency-first-13` | first | other | Foundation Process external run | left alone |
| `swift-concurrency-first-14` | first | other | Task type in parameter list | left alone |
| `swift-concurrency-holdout-01` | holdout | async_await | await expression | counted |
| `swift-concurrency-holdout-02` | holdout | async_await | async let binding | counted |
| `swift-concurrency-holdout-03` | holdout | task | Task initializer | counted |
| `swift-concurrency-holdout-04` | holdout | task | Task.detached | counted |
| `swift-concurrency-holdout-05` | holdout | channel_or_parallel | DispatchQueue.concurrentPerform | counted |
| `swift-concurrency-holdout-06` | holdout | executor | DispatchQueue.async | counted |
| `swift-concurrency-holdout-07` | holdout | timer | DispatchQueue.asyncAfter timer | counted |
| `swift-concurrency-holdout-08` | holdout | timer | Timer.scheduledTimer | counted |
| `swift-concurrency-holdout-09` | holdout | join | DispatchGroup.wait | counted |
| `swift-concurrency-holdout-10` | holdout | thread | Thread.detachNewThread | counted |
| `swift-concurrency-holdout-11` | holdout | other | NSLock.lock | left alone |
| `swift-concurrency-holdout-12` | holdout | timer | Thread.sleep | left alone |
| `swift-concurrency-holdout-13` | holdout | task | Task parameter type | left alone |
| `swift-concurrency-holdout-14` | holdout | other | Foundation Process.run | left alone |


784 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/concurrency.json`.
