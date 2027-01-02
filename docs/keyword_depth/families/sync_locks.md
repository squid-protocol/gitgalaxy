<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `sync_locks`

Child issue #12202 (epic #12170). Contract status `declared`; doc `docs/resource_family_contracts.md`.

> A site that acquires, releases or wraps a mutual-exclusion or atomic-ordering primitive so that threaded code does not race -- a lock or unlock call, a mutex, semaphore or synchronized region, an atomic operation -- in its own invocation form

Owner rulings:

- 2026-12-29 (#12170): EXEC CICS ENQ and DEQ are sites of this family alone, not of concurrency.

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 122/134 (91%) | 48/134 (35%) | #12175 |
| 2026-12-29 | hidden | claude-opus | 8/10 (80%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 84/85 (98%) | 56/85 (65%) | 12484 |
| 2026-12-30 | hidden | gemini-4-neon-high | 40/40 (100%) | 13/40 (32%) | 12527 |
| 2026-12-30 | hidden | gemini-4-neon-high | 50/50 (100%) | 17/50 (34%) | 12533 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| agc_assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | family | - | 13 | 17 | 22 | 8 | 0 |
| cobol | 2 | V4~ | 8/8 | 0/3 | 23 | 23 | 31 | 15 | 0 |
| cpp | 1 | V4~ | family | - | 13 | 17 | 23 | 7 | 0 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4~ | family | - | 13 | 17 | 22 | 8 | 0 |
| dart | 3 | V4~ | 8/8 | 0/3 | 12 | 11 | 16 | 7 | 0 |
| db2_sql | 2 | V4~ | 2/2 | 0/4 | 7 | 6 | 5 | 8 | 0 |
| dockerfile | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| fortran | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| go | 1 | V4~ | family | - | 13 | 17 | 20 | 10 | 1 |
| groovy | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| haskell | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 20 | 9 | 1 |
| hlasm | 2 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| java | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 1 |
| javascript | 1 | V4~ | family | - | 12 | 16 | 19 | 9 | 0 |
| jcl | 2 | V4~ | 2/2 | 0/4 | 12 | 12 | 8 | 16 | 4 |
| julia | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| kotlin | 1 | V4~ | family | - | 13 | 17 | 22 | 8 | 0 |
| lua | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| objective-c | 3 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| ocaml | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| perl | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| php | 1 | V4~ | family | - | 10 | 11 | 12 | 9 | 0 |
| pli | 2 | V4~ | 9/10 | 0/3 | 13 | 13 | 19 | 7 | 1 |
| postgresql | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V4~ | 10/10 | 0/4 | 15 | 14 | 21 | 8 | 1 |
| python | 1 | V4~ | family | - | 13 | 15 | 17 | 11 | 0 |
| r | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4~ | family | - | 13 | 16 | 19 | 10 | 0 |
| rust | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 0 |
| scala | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| scheme | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 0 |
| tcl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| zig | 3 | V4~ | 10/10 | 0/2 | 14 | 12 | 20 | 6 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| acquire | 8 | 5 | 6 | 6 | 5 | 2 | 4 | 3 | 6 | 8 | 7 | 6 |
| atomic | 4 | 4 | 5 | 7 | 5 | 9 | 4 | 2 | . | 1 | 9 | 3 |
| construct | 3 | 2 | 3 | 2 | 4 | 1 | 3 | 4 | 5 | 4 | 3 | 3 |
| other | 4 | 5 | 4 | 5 | 5 | 5 | 4 | 3 | 4 | 3 | 3 | 4 |
| region | . | 8 | 2 | 1 | 2 | 4 | 7 | 2 | 4 | 4 | 1 | 5 |
| release | 3 | 2 | 4 | 4 | 3 | . | 2 | 3 | 3 | 3 | 1 | 4 |
| semaphore | 3 | 1 | 3 | 2 | 3 | 1 | 4 | 3 | 2 | 2 | 2 | 3 |
| signal_or_wait | 5 | 3 | 3 | 3 | 3 | 6 | 2 | 1 | 4 | 4 | 4 | 2 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-sync_locks-first-01` | first | acquire | pthread_mutex_lock | counted |
| `c-sync_locks-first-02` | first | release | pthread_mutex_unlock | counted |
| `c-sync_locks-first-03` | first | construct | pthread_mutex_init | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `c-sync_locks-first-04` | first | signal_or_wait | pthread_cond_wait | counted |
| `c-sync_locks-first-05` | first | signal_or_wait | pthread_cond_signal | counted |
| `c-sync_locks-first-06` | first | atomic | C11 atomic_fetch_add_explicit | counted |
| `c-sync_locks-first-07` | first | acquire | pthread_rwlock_rdlock | counted |
| `c-sync_locks-first-08` | first | semaphore | sem_wait semaphore acquire | counted |
| `c-sync_locks-first-09` | first | signal_or_wait | sem_post semaphore release | counted |
| `c-sync_locks-first-10` | first | other | pthread_once | counted |
| `c-sync_locks-first-11` | first | other | pthread_create thread spawn | left alone |
| `c-sync_locks-first-12` | first | construct | mutex struct field declaration | left alone |
| `c-sync_locks-first-13` | first | acquire | object pool checkout | left alone |
| `c-sync_locks-holdout-01` | holdout | acquire | pthread_mutex_lock | counted |
| `c-sync_locks-holdout-02` | holdout | acquire | pthread_mutex_trylock | counted |
| `c-sync_locks-holdout-03` | holdout | release | pthread_mutex_unlock | counted |
| `c-sync_locks-holdout-04` | holdout | acquire | pthread_rwlock_rdlock | counted |
| `c-sync_locks-holdout-05` | holdout | release | pthread_rwlock_unlock | counted |
| `c-sync_locks-holdout-06` | holdout | acquire | pthread_spin_lock | counted |
| `c-sync_locks-holdout-07` | holdout | semaphore | sem_wait | counted |
| `c-sync_locks-holdout-08` | holdout | semaphore | sem_post | counted |
| `c-sync_locks-holdout-09` | holdout | acquire | flock | counted |
| `c-sync_locks-holdout-10` | holdout | atomic | atomic_fetch_add_explicit | counted |
| `c-sync_locks-holdout-11` | holdout | atomic | atomic_compare_exchange_weak_explicit | counted |
| `c-sync_locks-holdout-12` | holdout | atomic | atomic_thread_fence | counted |
| `c-sync_locks-holdout-13` | holdout | construct | pthread_mutex_init | left alone |
| `c-sync_locks-holdout-14` | holdout | other | mutex struct field declaration | left alone |
| `c-sync_locks-holdout-15` | holdout | other | pthread_create | left alone |
| `c-sync_locks-holdout-16` | holdout | signal_or_wait | pthread_join | left alone |
| `c-sync_locks-holdout-17` | holdout | signal_or_wait | pthread_barrier_wait | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-sync_locks-first-01` | first | region | std::lock_guard RAII lock | counted |
| `cpp-sync_locks-first-02` | first | region | std::unique_lock RAII lock | counted |
| `cpp-sync_locks-first-03` | first | region | std::scoped_lock multi-lock | counted |
| `cpp-sync_locks-first-04` | first | region | std::shared_lock reader lock | counted |
| `cpp-sync_locks-first-05` | first | atomic | std::atomic fetch_add | counted |
| `cpp-sync_locks-first-06` | first | signal_or_wait | condition_variable wait | counted |
| `cpp-sync_locks-first-07` | first | signal_or_wait | condition_variable notify_one | counted |
| `cpp-sync_locks-first-08` | first | acquire | std::mutex lock | counted |
| `cpp-sync_locks-first-09` | first | release | std::mutex unlock | counted |
| `cpp-sync_locks-first-10` | first | other | std::call_once | counted |
| `cpp-sync_locks-first-11` | first | other | std::future get await | left alone |
| `cpp-sync_locks-first-12` | first | construct | mutex field declaration | left alone |
| `cpp-sync_locks-first-13` | first | acquire | connection pool borrow | left alone |
| `cpp-sync_locks-holdout-01` | holdout | region | std::lock_guard | counted |
| `cpp-sync_locks-holdout-02` | holdout | region | std::scoped_lock | counted |
| `cpp-sync_locks-holdout-03` | holdout | region | std::unique_lock | counted |
| `cpp-sync_locks-holdout-04` | holdout | region | std::shared_lock | counted |
| `cpp-sync_locks-holdout-05` | holdout | acquire | std::mutex::lock | counted |
| `cpp-sync_locks-holdout-06` | holdout | acquire | std::mutex::try_lock | counted |
| `cpp-sync_locks-holdout-07` | holdout | release | std::mutex::unlock | counted |
| `cpp-sync_locks-holdout-08` | holdout | acquire | std::lock multi-mutex acquire | counted |
| `cpp-sync_locks-holdout-09` | holdout | atomic | std::atomic::fetch_add | counted |
| `cpp-sync_locks-holdout-10` | holdout | atomic | std::atomic::compare_exchange_weak | counted |
| `cpp-sync_locks-holdout-11` | holdout | atomic | std::atomic_thread_fence | counted |
| `cpp-sync_locks-holdout-12` | holdout | semaphore | std::counting_semaphore::try_acquire_for | counted |
| `cpp-sync_locks-holdout-13` | holdout | construct | std::mutex construction | left alone |
| `cpp-sync_locks-holdout-14` | holdout | other | mutex field type declaration | left alone |
| `cpp-sync_locks-holdout-15` | holdout | other | std::async task launch | left alone |
| `cpp-sync_locks-holdout-16` | holdout | signal_or_wait | std::latch::wait | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `cpp-sync_locks-holdout-17` | holdout | other | boost::object_pool::construct | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-sync_locks-first-01` | first | region | lock statement region | counted |
| `csharp-sync_locks-first-02` | first | construct | SemaphoreSlim construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `csharp-sync_locks-first-03` | first | semaphore | SemaphoreSlim Wait call | counted |
| `csharp-sync_locks-first-04` | first | release | SemaphoreSlim Release call | counted |
| `csharp-sync_locks-first-05` | first | atomic | Interlocked.Increment atomic | counted |
| `csharp-sync_locks-first-06` | first | atomic | Interlocked.CompareExchange CAS | counted |
| `csharp-sync_locks-first-07` | first | acquire | Monitor.Enter lock acquisition | counted |
| `csharp-sync_locks-first-08` | first | release | Monitor.Exit lock release | counted |
| `csharp-sync_locks-first-09` | first | acquire | ReaderWriterLockSlim EnterReadLock | counted |
| `csharp-sync_locks-first-10` | first | signal_or_wait | ManualResetEventSlim Wait call | counted |
| `csharp-sync_locks-first-11` | first | signal_or_wait | await async task | left alone |
| `csharp-sync_locks-first-12` | first | construct | ReaderWriterLockSlim parameter type | left alone |
| `csharp-sync_locks-first-13` | first | other | ArrayPool object pool rent | left alone |
| `csharp-sync_locks-holdout-01` | holdout | region | lock statement | counted |
| `csharp-sync_locks-holdout-02` | holdout | acquire | Monitor.Enter | counted |
| `csharp-sync_locks-holdout-03` | holdout | release | Monitor.Exit | counted |
| `csharp-sync_locks-holdout-04` | holdout | acquire | Monitor.TryEnter with timeout | counted |
| `csharp-sync_locks-holdout-05` | holdout | acquire | ReaderWriterLockSlim.EnterReadLock | counted |
| `csharp-sync_locks-holdout-06` | holdout | release | ReaderWriterLockSlim.ExitWriteLock | counted |
| `csharp-sync_locks-holdout-07` | holdout | semaphore | SemaphoreSlim.WaitAsync | counted |
| `csharp-sync_locks-holdout-08` | holdout | semaphore | SemaphoreSlim.Release | counted |
| `csharp-sync_locks-holdout-09` | holdout | acquire | Mutex.WaitOne | counted |
| `csharp-sync_locks-holdout-10` | holdout | atomic | Interlocked.Increment | counted |
| `csharp-sync_locks-holdout-11` | holdout | atomic | Interlocked.CompareExchange | counted |
| `csharp-sync_locks-holdout-12` | holdout | atomic | Volatile.Write | counted |
| `csharp-sync_locks-holdout-13` | holdout | construct | SemaphoreSlim constructor | left alone |
| `csharp-sync_locks-holdout-14` | holdout | signal_or_wait | CountdownEvent.Wait | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `csharp-sync_locks-holdout-15` | holdout | other | Task.WhenAll awaiting tasks | left alone |
| `csharp-sync_locks-holdout-16` | holdout | other | ReaderWriterLockSlim parameter type | left alone |
| `csharp-sync_locks-holdout-17` | holdout | other | ArrayPool.Rent object pool | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-sync_locks-first-01` | first | acquire | Mutex Lock call | counted |
| `go-sync_locks-first-02` | first | release | Mutex Unlock call | counted |
| `go-sync_locks-first-03` | first | acquire | RWMutex RLock call | counted |
| `go-sync_locks-first-04` | first | release | RWMutex RUnlock call | counted |
| `go-sync_locks-first-05` | first | signal_or_wait | WaitGroup Wait call | left alone (ruled: wg.Wait() is concurrency (owner ruling 2026-12-11)) |
| `go-sync_locks-first-06` | first | region | Once Do synchronized call | counted |
| `go-sync_locks-first-07` | first | atomic | atomic.AddInt64 increment | counted |
| `go-sync_locks-first-08` | first | atomic | atomic.CompareAndSwapInt32 CAS | counted |
| `go-sync_locks-first-09` | first | signal_or_wait | Cond Broadcast signal | counted |
| `go-sync_locks-first-10` | first | semaphore | x/sync semaphore.NewWeighted | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `go-sync_locks-first-11` | first | other | goroutine launch | left alone |
| `go-sync_locks-first-12` | first | other | sync.Pool object pool | left alone |
| `go-sync_locks-first-13` | first | construct | sync.Mutex struct field type | left alone |
| `go-sync_locks-holdout-01` | holdout | acquire | sync.Mutex.Lock | counted |
| `go-sync_locks-holdout-02` | holdout | release | sync.Mutex.Unlock | counted |
| `go-sync_locks-holdout-03` | holdout | acquire | sync.Mutex.TryLock | counted |
| `go-sync_locks-holdout-04` | holdout | acquire | sync.RWMutex.RLock | counted |
| `go-sync_locks-holdout-05` | holdout | release | sync.RWMutex.RUnlock | counted |
| `go-sync_locks-holdout-06` | holdout | atomic | atomic.AddInt64 | counted |
| `go-sync_locks-holdout-07` | holdout | atomic | atomic.CompareAndSwapInt32 | counted |
| `go-sync_locks-holdout-08` | holdout | atomic | atomic.LoadUint64 | counted |
| `go-sync_locks-holdout-09` | holdout | atomic | atomic.StoreInt32 | counted |
| `go-sync_locks-holdout-10` | holdout | atomic | atomic.Pointer.Swap | missed |
| `go-sync_locks-holdout-11` | holdout | semaphore | x/sync/semaphore Weighted.Acquire | counted |
| `go-sync_locks-holdout-12` | holdout | acquire | syscall.Flock file lock | counted |
| `go-sync_locks-holdout-13` | holdout | signal_or_wait | sync.WaitGroup.Wait | left alone |
| `go-sync_locks-holdout-14` | holdout | other | goroutine launch | left alone |
| `go-sync_locks-holdout-15` | holdout | construct | sync.RWMutex struct literal | left alone |
| `go-sync_locks-holdout-16` | holdout | other | sync.Mutex struct field declaration | left alone |
| `go-sync_locks-holdout-17` | holdout | other | sync.Pool object pool | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-sync_locks-first-01` | first | region | synchronized block | counted |
| `java-sync_locks-first-02` | first | acquire | Lock lock acquisition | counted |
| `java-sync_locks-first-03` | first | release | Lock unlock release | counted |
| `java-sync_locks-first-04` | first | construct | ReentrantLock construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `java-sync_locks-first-05` | first | atomic | AtomicLong incrementAndGet | counted |
| `java-sync_locks-first-06` | first | atomic | AtomicReference compareAndSet | counted |
| `java-sync_locks-first-07` | first | semaphore | Semaphore acquire call | counted |
| `java-sync_locks-first-08` | first | signal_or_wait | CountDownLatch await call | counted |
| `java-sync_locks-first-09` | first | signal_or_wait | Object notifyAll signal | counted |
| `java-sync_locks-first-10` | first | construct | ReentrantReadWriteLock construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `java-sync_locks-first-11` | first | other | ExecutorService submit task | left alone |
| `java-sync_locks-first-12` | first | construct | ReentrantLock record field type | left alone |
| `java-sync_locks-first-13` | first | other | HashMap object cache | left alone |
| `java-sync_locks-holdout-01` | holdout | region | synchronized block | counted |
| `java-sync_locks-holdout-02` | holdout | acquire | Lock.lock call | counted |
| `java-sync_locks-holdout-03` | holdout | acquire | Lock.tryLock with timeout | counted |
| `java-sync_locks-holdout-04` | holdout | acquire | StampedLock.writeLock | missed |
| `java-sync_locks-holdout-05` | holdout | release | Lock.unlock call | counted |
| `java-sync_locks-holdout-06` | holdout | release | StampedLock.unlockWrite | counted |
| `java-sync_locks-holdout-07` | holdout | semaphore | Semaphore.acquire | counted |
| `java-sync_locks-holdout-08` | holdout | semaphore | Semaphore.release | counted |
| `java-sync_locks-holdout-09` | holdout | atomic | AtomicInteger.incrementAndGet | counted |
| `java-sync_locks-holdout-10` | holdout | atomic | AtomicReference.compareAndSet | counted |
| `java-sync_locks-holdout-11` | holdout | atomic | VarHandle.setRelease | counted |
| `java-sync_locks-holdout-12` | holdout | acquire | FileChannel.lock | counted |
| `java-sync_locks-holdout-13` | holdout | construct | ReentrantLock constructor | left alone |
| `java-sync_locks-holdout-14` | holdout | signal_or_wait | CountDownLatch.await | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `java-sync_locks-holdout-15` | holdout | other | CompletableFuture.supplyAsync | left alone |
| `java-sync_locks-holdout-16` | holdout | other | ReadWriteLock field declaration | left alone |
| `java-sync_locks-holdout-17` | holdout | other | ConcurrentHashMap cache lookup | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-sync_locks-first-01` | first | region | Web Locks request region | counted |
| `javascript-sync_locks-first-02` | first | region | async-mutex runExclusive region | counted |
| `javascript-sync_locks-first-03` | first | atomic | Atomics.load read | counted |
| `javascript-sync_locks-first-04` | first | atomic | Atomics.store write | counted |
| `javascript-sync_locks-first-05` | first | atomic | Atomics.add increment | counted |
| `javascript-sync_locks-first-06` | first | atomic | Atomics.compareExchange CAS | counted |
| `javascript-sync_locks-first-07` | first | signal_or_wait | Atomics.wait futex wait | counted |
| `javascript-sync_locks-first-08` | first | signal_or_wait | Atomics.notify futex wake | counted |
| `javascript-sync_locks-first-09` | first | semaphore | async-mutex Semaphore construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `javascript-sync_locks-first-10` | first | signal_or_wait | await promise call | left alone |
| `javascript-sync_locks-first-11` | first | other | Worker thread creation | left alone |
| `javascript-sync_locks-first-12` | first | acquire | DOM requestPointerLock call | left alone |
| `javascript-sync_locks-holdout-01` | holdout | atomic | Atomics.load | counted |
| `javascript-sync_locks-holdout-02` | holdout | atomic | Atomics.store | counted |
| `javascript-sync_locks-holdout-03` | holdout | atomic | Atomics.compareExchange | counted |
| `javascript-sync_locks-holdout-04` | holdout | atomic | Atomics.exchange | counted |
| `javascript-sync_locks-holdout-05` | holdout | atomic | Atomics.add | counted |
| `javascript-sync_locks-holdout-06` | holdout | signal_or_wait | Atomics.wait | counted |
| `javascript-sync_locks-holdout-07` | holdout | signal_or_wait | Atomics.notify | counted |
| `javascript-sync_locks-holdout-08` | holdout | signal_or_wait | Atomics.waitAsync | counted |
| `javascript-sync_locks-holdout-09` | holdout | region | Web Locks API request | counted |
| `javascript-sync_locks-holdout-10` | holdout | acquire | async-mutex Mutex.acquire | counted |
| `javascript-sync_locks-holdout-11` | holdout | region | async-mutex runExclusive | counted |
| `javascript-sync_locks-holdout-12` | holdout | other | Promise.all awaiting work | left alone |
| `javascript-sync_locks-holdout-13` | holdout | other | Worker thread creation | left alone |
| `javascript-sync_locks-holdout-14` | holdout | construct | Mutex constructor | left alone |
| `javascript-sync_locks-holdout-15` | holdout | other | Int32Array view construction | left alone |
| `javascript-sync_locks-holdout-16` | holdout | other | Map object cache lookup | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-sync_locks-first-01` | first | region | synchronized block | counted |
| `kotlin-sync_locks-first-02` | first | region | Lock.withLock block | counted |
| `kotlin-sync_locks-first-03` | first | atomic | AtomicInteger.incrementAndGet | counted |
| `kotlin-sync_locks-first-04` | first | region | ReentrantReadWriteLock.read | counted |
| `kotlin-sync_locks-first-05` | first | atomic | AtomicReference.compareAndSet | counted |
| `kotlin-sync_locks-first-06` | first | construct | ReentrantLock constructor | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `kotlin-sync_locks-first-07` | first | acquire | Lock.lock | counted |
| `kotlin-sync_locks-first-08` | first | release | Lock.unlock | counted |
| `kotlin-sync_locks-first-09` | first | semaphore | Coroutine Semaphore.withPermit | counted |
| `kotlin-sync_locks-first-10` | first | signal_or_wait | CountDownLatch.await | counted |
| `kotlin-sync_locks-first-11` | first | other | Deferred.await call | left alone |
| `kotlin-sync_locks-first-12` | first | construct | lock lambda parameter type | left alone |
| `kotlin-sync_locks-first-13` | first | acquire | connection pool getConnection | left alone |
| `kotlin-sync_locks-holdout-01` | holdout | region | synchronized block | counted |
| `kotlin-sync_locks-holdout-02` | holdout | region | Lock.withLock | counted |
| `kotlin-sync_locks-holdout-03` | holdout | region | ReentrantReadWriteLock.read | counted |
| `kotlin-sync_locks-holdout-04` | holdout | region | ReentrantReadWriteLock.write | counted |
| `kotlin-sync_locks-holdout-05` | holdout | acquire | Lock.lock | counted |
| `kotlin-sync_locks-holdout-06` | holdout | acquire | Lock.tryLock | counted |
| `kotlin-sync_locks-holdout-07` | holdout | release | Lock.unlock | counted |
| `kotlin-sync_locks-holdout-08` | holdout | semaphore | Semaphore.acquire | counted |
| `kotlin-sync_locks-holdout-09` | holdout | semaphore | Semaphore.release | counted |
| `kotlin-sync_locks-holdout-10` | holdout | semaphore | coroutines Semaphore.withPermit | counted |
| `kotlin-sync_locks-holdout-11` | holdout | atomic | AtomicInteger.incrementAndGet | counted |
| `kotlin-sync_locks-holdout-12` | holdout | atomic | AtomicReference.compareAndSet | counted |
| `kotlin-sync_locks-holdout-13` | holdout | construct | ReentrantLock construction | left alone |
| `kotlin-sync_locks-holdout-14` | holdout | other | lock parameter type | left alone |
| `kotlin-sync_locks-holdout-15` | holdout | other | Deferred.await | left alone |
| `kotlin-sync_locks-holdout-16` | holdout | signal_or_wait | CountDownLatch.await | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `kotlin-sync_locks-holdout-17` | holdout | other | object cache lookup | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-sync_locks-first-01` | first | acquire | flock exclusive acquire | counted |
| `php-sync_locks-first-02` | first | release | flock release | counted |
| `php-sync_locks-first-03` | first | region | Laravel Cache::lock block | counted |
| `php-sync_locks-first-04` | first | construct | sem_get semaphore handle | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `php-sync_locks-first-05` | first | semaphore | sem_acquire | counted |
| `php-sync_locks-first-06` | first | release | sem_release | counted |
| `php-sync_locks-first-07` | first | atomic | apcu_cas compare-and-swap | counted |
| `php-sync_locks-first-08` | first | other | Fiber::start invocation | left alone |
| `php-sync_locks-first-09` | first | acquire | cache pool getItem | left alone |
| `php-sync_locks-first-10` | first | construct | lock parameter type hint | left alone |
| `php-sync_locks-holdout-01` | holdout | acquire | flock exclusive acquire | counted |
| `php-sync_locks-holdout-02` | holdout | release | flock release | counted |
| `php-sync_locks-holdout-03` | holdout | semaphore | sem_acquire | counted |
| `php-sync_locks-holdout-04` | holdout | semaphore | sem_release | counted |
| `php-sync_locks-holdout-05` | holdout | region | Laravel Cache::lock block | counted |
| `php-sync_locks-holdout-06` | holdout | atomic | apcu_cas | counted |
| `php-sync_locks-holdout-07` | holdout | construct | sem_get handle creation | left alone |
| `php-sync_locks-holdout-08` | holdout | construct | LockFactory::createLock | left alone |
| `php-sync_locks-holdout-09` | holdout | other | LockInterface parameter type | left alone |
| `php-sync_locks-holdout-10` | holdout | signal_or_wait | pcntl_waitpid | left alone |
| `php-sync_locks-holdout-11` | holdout | other | connection pool borrow | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-sync_locks-first-01` | first | region | with lock region | counted |
| `python-sync_locks-first-02` | first | construct | threading.Lock construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `python-sync_locks-first-03` | first | acquire | lock acquire call | counted |
| `python-sync_locks-first-04` | first | release | lock release call | counted |
| `python-sync_locks-first-05` | first | semaphore | threading.Semaphore construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `python-sync_locks-first-06` | first | construct | asyncio.Lock construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `python-sync_locks-first-07` | first | signal_or_wait | Event wait call | counted |
| `python-sync_locks-first-08` | first | signal_or_wait | Condition notify_all call | counted |
| `python-sync_locks-first-09` | first | construct | threading.RLock construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `python-sync_locks-first-10` | first | acquire | fcntl.flock file lock | counted |
| `python-sync_locks-first-11` | first | other | Thread start without lock | left alone |
| `python-sync_locks-first-12` | first | construct | Lock parameter type annotation | left alone |
| `python-sync_locks-first-13` | first | signal_or_wait | await coroutine call | left alone |
| `python-sync_locks-holdout-01` | holdout | acquire | Lock.acquire call | counted |
| `python-sync_locks-holdout-02` | holdout | release | Lock.release call | counted |
| `python-sync_locks-holdout-03` | holdout | region | with lock region | counted |
| `python-sync_locks-holdout-04` | holdout | region | async with lock region | counted |
| `python-sync_locks-holdout-05` | holdout | semaphore | asyncio.Semaphore.acquire | counted |
| `python-sync_locks-holdout-06` | holdout | acquire | fcntl.flock advisory lock | counted |
| `python-sync_locks-holdout-07` | holdout | release | fcntl.lockf unlock | counted |
| `python-sync_locks-holdout-08` | holdout | acquire | fcntl.fcntl F_SETLKW lock | counted |
| `python-sync_locks-holdout-09` | holdout | acquire | msvcrt.locking region lock | counted |
| `python-sync_locks-holdout-10` | holdout | region | redis-py distributed lock region | counted |
| `python-sync_locks-holdout-11` | holdout | construct | RLock construction | left alone |
| `python-sync_locks-holdout-12` | holdout | other | Lock parameter type annotation | left alone |
| `python-sync_locks-holdout-13` | holdout | other | Thread.start launch | left alone |
| `python-sync_locks-holdout-14` | holdout | signal_or_wait | Barrier.wait synchronization | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `python-sync_locks-holdout-15` | holdout | other | functools.lru_cache decorator | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-sync_locks-first-01` | first | region | Mutex#synchronize block | counted |
| `ruby-sync_locks-first-02` | first | construct | Mutex.new constructor | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `ruby-sync_locks-first-03` | first | acquire | Mutex#lock | counted |
| `ruby-sync_locks-first-04` | first | release | Mutex#unlock | counted |
| `ruby-sync_locks-first-05` | first | acquire | Mutex#try_lock | counted |
| `ruby-sync_locks-first-06` | first | signal_or_wait | ConditionVariable#wait | counted |
| `ruby-sync_locks-first-07` | first | signal_or_wait | ConditionVariable#signal | counted |
| `ruby-sync_locks-first-08` | first | construct | Monitor.new constructor | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `ruby-sync_locks-first-09` | first | region | Concurrent::ReadWriteLock with_read_lock | counted |
| `ruby-sync_locks-first-10` | first | semaphore | Concurrent::Semaphore.new | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `ruby-sync_locks-first-11` | first | other | Thread.new spawn | left alone |
| `ruby-sync_locks-first-12` | first | acquire | Rails.cache.fetch lookup | left alone |
| `ruby-sync_locks-first-13` | first | construct | Struct mutex field declaration | left alone |
| `ruby-sync_locks-holdout-01` | holdout | region | Mutex#synchronize | counted |
| `ruby-sync_locks-holdout-02` | holdout | acquire | Mutex#lock | counted |
| `ruby-sync_locks-holdout-03` | holdout | acquire | Mutex#try_lock | counted |
| `ruby-sync_locks-holdout-04` | holdout | release | Mutex#unlock | counted |
| `ruby-sync_locks-holdout-05` | holdout | region | Monitor#mon_synchronize | counted |
| `ruby-sync_locks-holdout-06` | holdout | acquire | Monitor#mon_enter | counted |
| `ruby-sync_locks-holdout-07` | holdout | acquire | Monitor#mon_try_enter | counted |
| `ruby-sync_locks-holdout-08` | holdout | release | Monitor#mon_exit | counted |
| `ruby-sync_locks-holdout-09` | holdout | acquire | File#flock | counted |
| `ruby-sync_locks-holdout-10` | holdout | semaphore | Concurrent::Semaphore#acquire | counted |
| `ruby-sync_locks-holdout-11` | holdout | atomic | Concurrent::AtomicReference#compare_and_set | counted |
| `ruby-sync_locks-holdout-12` | holdout | construct | Mutex.new construction | left alone |
| `ruby-sync_locks-holdout-13` | holdout | other | Thread.new spawn | left alone |
| `ruby-sync_locks-holdout-14` | holdout | signal_or_wait | Thread#join | left alone |
| `ruby-sync_locks-holdout-15` | holdout | signal_or_wait | Concurrent::CountDownLatch#wait | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `ruby-sync_locks-holdout-16` | holdout | other | ConnectionPool#with | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-sync_locks-first-01` | first | acquire | Mutex lock acquisition | counted |
| `rust-sync_locks-first-02` | first | construct | Mutex::new construction | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `rust-sync_locks-first-03` | first | acquire | RwLock read acquisition | counted |
| `rust-sync_locks-first-04` | first | acquire | RwLock write acquisition | counted |
| `rust-sync_locks-first-05` | first | atomic | Atomic fetch_add increment | counted |
| `rust-sync_locks-first-06` | first | atomic | Atomic compare_exchange CAS | counted |
| `rust-sync_locks-first-07` | first | atomic | Atomic load read | counted |
| `rust-sync_locks-first-08` | first | signal_or_wait | Condvar wait call | counted |
| `rust-sync_locks-first-09` | first | region | Once call_once region | counted |
| `rust-sync_locks-first-10` | first | semaphore | tokio Semaphore::new | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `rust-sync_locks-first-11` | first | other | thread::spawn task launch | left alone |
| `rust-sync_locks-first-12` | first | signal_or_wait | future await expression | left alone |
| `rust-sync_locks-first-13` | first | construct | Mutex struct field declaration | left alone |
| `rust-sync_locks-holdout-01` | holdout | acquire | Mutex::lock | counted |
| `rust-sync_locks-holdout-02` | holdout | acquire | Mutex::try_lock | counted |
| `rust-sync_locks-holdout-03` | holdout | acquire | RwLock::read | counted |
| `rust-sync_locks-holdout-04` | holdout | acquire | RwLock::write | counted |
| `rust-sync_locks-holdout-05` | holdout | release | parking_lot MutexGuard::unlock_fair | counted |
| `rust-sync_locks-holdout-06` | holdout | atomic | AtomicUsize::load | counted |
| `rust-sync_locks-holdout-07` | holdout | atomic | AtomicBool::store | counted |
| `rust-sync_locks-holdout-08` | holdout | atomic | AtomicU64::fetch_add | counted |
| `rust-sync_locks-holdout-09` | holdout | atomic | AtomicUsize::compare_exchange | counted |
| `rust-sync_locks-holdout-10` | holdout | atomic | AtomicPtr::swap | counted |
| `rust-sync_locks-holdout-11` | holdout | atomic | std::sync::atomic::fence | counted |
| `rust-sync_locks-holdout-12` | holdout | semaphore | tokio Semaphore::acquire | counted |
| `rust-sync_locks-holdout-13` | holdout | construct | Mutex::new construction | left alone |
| `rust-sync_locks-holdout-14` | holdout | other | RwLock struct field declaration | left alone |
| `rust-sync_locks-holdout-15` | holdout | signal_or_wait | Barrier::wait | counted (ruled: owner ruling 2026-12-26: waiting on a latch or barrier is a site) |
| `rust-sync_locks-holdout-16` | holdout | other | std::thread::spawn | left alone |
| `rust-sync_locks-holdout-17` | holdout | signal_or_wait | JoinHandle::join | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-sync_locks-first-01` | first | region | DispatchQueue.sync block | counted |
| `swift-sync_locks-first-02` | first | acquire | NSLock.lock | counted |
| `swift-sync_locks-first-03` | first | release | NSLock.unlock | counted |
| `swift-sync_locks-first-04` | first | region | NSLock.withLock block | counted |
| `swift-sync_locks-first-05` | first | semaphore | DispatchSemaphore.wait | counted |
| `swift-sync_locks-first-06` | first | signal_or_wait | DispatchSemaphore.signal | counted |
| `swift-sync_locks-first-07` | first | acquire | os_unfair_lock_lock | counted |
| `swift-sync_locks-first-08` | first | release | os_unfair_lock_unlock | counted |
| `swift-sync_locks-first-09` | first | construct | OSAllocatedUnfairLock init | left alone (ruled: owner ruling 2026-12-26: creating a lock is not a site) |
| `swift-sync_locks-first-10` | first | atomic | Atomic.wrappingAdd | counted |
| `swift-sync_locks-first-11` | first | other | Task creation | left alone |
| `swift-sync_locks-first-12` | first | acquire | NSCache object lookup | left alone |
| `swift-sync_locks-first-13` | first | construct | lock field declaration | left alone |
| `swift-sync_locks-holdout-01` | holdout | acquire | NSLock.lock | counted |
| `swift-sync_locks-holdout-02` | holdout | acquire | NSLock.try | counted |
| `swift-sync_locks-holdout-03` | holdout | release | NSLock.unlock | counted |
| `swift-sync_locks-holdout-04` | holdout | region | NSLocking.withLock | counted |
| `swift-sync_locks-holdout-05` | holdout | region | Mutex.withLockIfAvailable | counted |
| `swift-sync_locks-holdout-06` | holdout | acquire | os_unfair_lock_lock | counted |
| `swift-sync_locks-holdout-07` | holdout | release | os_unfair_lock_unlock | counted |
| `swift-sync_locks-holdout-08` | holdout | semaphore | DispatchSemaphore.wait | counted |
| `swift-sync_locks-holdout-09` | holdout | semaphore | DispatchSemaphore.signal | counted |
| `swift-sync_locks-holdout-10` | holdout | region | DispatchQueue.sync barrier | counted |
| `swift-sync_locks-holdout-11` | holdout | atomic | Atomic.wrappingAdd | counted |
| `swift-sync_locks-holdout-12` | holdout | atomic | Atomic.compareExchange | counted |
| `swift-sync_locks-holdout-13` | holdout | construct | NSLock construction | left alone |
| `swift-sync_locks-holdout-14` | holdout | other | lock parameter type | left alone |
| `swift-sync_locks-holdout-15` | holdout | other | await Task.value | left alone |
| `swift-sync_locks-holdout-16` | holdout | signal_or_wait | DispatchGroup.wait | left alone |
| `swift-sync_locks-holdout-17` | holdout | other | NSCache lookup | left alone |


551 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/sync_locks.json`.
