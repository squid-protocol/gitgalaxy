"""Strict unit tests for language-neutral temporal verbs (#11521).

Covers:
  1. Lossless mapping of every CICS task verb (`core/cics_tasks.py`) onto the 7-verb
     vocabulary, including timed START emitting both `spawn_detached` and `defer`.
  2. Lossless mapping of JCL job/step guards (`core/job_flow.py`) onto `step_guard`.
  3. Strict Go extraction of all 7 verbs with negative/decoy tests for every
     documented exclusion (`defer f.Close()`, `if err != nil`, `ch <- v`,
     `chan<-`/`<-chan`, `httpClient.Do`, `server.Stop`, `rows.Err()`, `wg.Add`/`Done`,
     comments, and string literals).
  4. Cross-paradigm comparability between a CICS region and a Go service.
  5. Linear-time ReDoS safety on pathological inputs.
"""

from _timing import REDOS_LIMIT_S, assert_cpu_below

from gitgalaxy.core.cics_tasks import _TASK_VERBS, extract_cics_tasks
from gitgalaxy.core.job_flow import jcl_job_flow
from gitgalaxy.core.temporal_verbs import (
    TEMPORAL_VERBS,
    extract_go_temporal_verbs,
    extract_temporal_verbs,
    map_cics_tasks_to_temporal_verbs,
    map_job_flow_to_temporal_verbs,
)


# ==============================================================================
# 1. CICS task control -> neutral temporal verbs (lossless)
# ==============================================================================


def test_every_cics_task_verb_maps_to_a_canonical_temporal_verb():
    """Every verb in cics_tasks._TASK_VERBS must map without loss."""
    synthetic = [{"verb": v, "name": "TGT", "token": "TOK", "line": i + 1} for i, v in enumerate(_TASK_VERBS)]
    rows = map_cics_tasks_to_temporal_verbs(synthetic)
    assert len(rows) == len(_TASK_VERBS)
    assert {r["source_verb"] for r in rows} == set(_TASK_VERBS)
    assert {r["verb"] for r in rows} <= set(TEMPORAL_VERBS)


def test_cics_cobol_end_to_end_all_task_constructs():
    cobol = """
       IDENTIFICATION DIVISION.
       PROGRAM-ID. TMPDEMO.
       PROCEDURE DIVISION.
           EXEC CICS RUN TRANSID('OCR1') CHANNEL('CH1') CHILD(WS-TOK) END-EXEC.
           EXEC CICS FETCH CHILD(WS-TOK) CHANNEL(WS-RET) END-EXEC.
           EXEC CICS FREE CHILD(WS-TOK) END-EXEC.
           EXEC CICS START TRANSID('BKG1') REQID('R1') END-EXEC.
           EXEC CICS START TRANSID('BKG2') REQID('R2') AFTER SECONDS(30) END-EXEC.
           EXEC CICS START ATTACH TRANSID('ATT1') END-EXEC.
           EXEC CICS DELAY INTERVAL(000500) REQID('D1') END-EXEC.
           EXEC CICS POST INTERVAL(000100) SET(WS-ECB) REQID('P1') END-EXEC.
           EXEC CICS WAIT EVENT ECADDR(WS-ECB) END-EXEC.
           EXEC CICS WAIT EXTERNAL ECBLIST(WS-LIST) NUMEVENTS(2) END-EXEC.
           EXEC CICS WAITCICS ECBLIST(WS-LIST) NUMEVENTS(1) END-EXEC.
           EXEC CICS RETRIEVE INTO(WS-DATA) END-EXEC.
           EXEC CICS ENQ RESOURCE('ACCT-LOCK') END-EXEC.
           EXEC CICS DEQ RESOURCE('ACCT-LOCK') END-EXEC.
           EXEC CICS CANCEL REQID('R2') TRANSID('BKG2') END-EXEC.
           STOP RUN.
    """
    tasks = extract_cics_tasks(cobol)
    verbs = map_cics_tasks_to_temporal_verbs(tasks)

    # 15 CICS commands; timed START emits both spawn_detached and defer -> 16 rows.
    assert len(tasks) == 15
    assert len(verbs) == 16

    by_src = {}
    for row in verbs:
        by_src.setdefault(row["source_verb"], []).append(row)

    assert by_src["RUN"][0]["verb"] == "spawn_detached"
    assert by_src["RUN"][0]["target"] == "OCR1"
    assert by_src["RUN"][0]["token"] == "WS-TOK"
    assert "CHANNEL(CH1)" in (by_src["RUN"][0]["detail"] or "")

    assert by_src["FETCH CHILD"][0]["verb"] == "collect"
    assert by_src["FETCH CHILD"][0]["token"] == "WS-TOK"

    assert by_src["FREE CHILD"][0]["verb"] == "collect"
    assert by_src["FREE CHILD"][0]["token"] == "WS-TOK"
    assert by_src["FREE CHILD"][0]["detail"] == "free"

    # Untimed START -> 1 row (spawn_detached); timed START -> 2 rows (spawn_detached + defer).
    start_rows = by_src["START"]
    assert [(r["verb"], r["target"], r["token"], bool(r["timing"])) for r in start_rows] == [
        ("spawn_detached", "BKG1", "'R1'", False),
        ("spawn_detached", "BKG2", "'R2'", True),
        ("defer", "BKG2", "'R2'", True),
    ]
    assert "AFTER" in (start_rows[2]["timing"] or "") and "SECONDS(30)" in (start_rows[2]["timing"] or "")

    assert by_src["START ATTACH"][0]["verb"] == "spawn_detached"
    assert by_src["DELAY"][0]["verb"] == "defer"
    assert by_src["POST"][0]["verb"] == "defer"
    assert by_src["WAIT EVENT"][0]["verb"] == "await_event"
    assert by_src["WAIT EXTERNAL"][0]["verb"] == "await_event"
    assert by_src["WAITCICS"][0]["verb"] == "await_event"
    assert by_src["RETRIEVE"][0]["verb"] == "await_event"
    assert by_src["RETRIEVE"][0]["target"] == "WS-DATA"
    assert by_src["ENQ"][0]["verb"] == "serialise"
    assert by_src["ENQ"][0]["target"] == "ACCT-LOCK"
    assert by_src["ENQ"][0]["detail"] == "acquire"
    assert by_src["DEQ"][0]["verb"] == "serialise"
    assert by_src["DEQ"][0]["detail"] == "release"
    assert by_src["CANCEL"][0]["verb"] == "cancel"
    assert by_src["CANCEL"][0]["target"] == "BKG2"
    assert by_src["CANCEL"][0]["token"] == "'R2'"


# ==============================================================================
# 2. JCL job flow -> step_guard (lossless)
# ==============================================================================


def test_jcl_job_flow_maps_cond_and_if_to_step_guard():
    jcl = """//DAILY   JOB (ACCT),'BATCH',COND=(8,LT)
//STEP1   EXEC PGM=EXTRACT
//OUT1    DD DSN=PROD.STAGE1,DISP=(NEW,CATLG,DELETE)
//STEP2   EXEC PGM=TRANSFORM,COND=(0,NE,STEP1)
// IF (STEP2.RC = 0) THEN
//STEP3   EXEC PGM=LOAD,COND=(4,LT)
// ELSE
//STEP4   EXEC PGM=NOTIFY
// ENDIF
"""
    flow = jcl_job_flow(jcl)
    verbs = map_job_flow_to_temporal_verbs(flow)

    assert all(r["verb"] == "step_guard" for r in verbs)
    got = [(r["source_verb"], r["target"], r["detail"]) for r in verbs]
    assert got == [
        ("JOB COND", "DAILY", "(8,LT)"),
        ("EXEC COND", "STEP2", "(0,NE,STEP1)"),
        ("EXEC COND", "STEP3", "(4,LT)"),
        ("JCL IF", "STEP3", "(STEP2.RC = 0)"),
        ("JCL IF", "STEP4", "NOT (STEP2.RC = 0)"),
    ]


# ==============================================================================
# 3. Go strict extraction (all 7 verbs + exclusions)
# ==============================================================================


def test_go_emits_all_seven_verbs_from_idiomatic_source():
    go_src = """package worker

import (
    "context"
    "errors"
    "os/signal"
    "sync"
    "time"

    "golang.org/x/sync/errgroup"
    "golang.org/x/sync/semaphore"
)

func runPipeline(parent context.Context, jobs <-chan string, out chan<- string) error {
    ctx, cancel := context.WithTimeout(parent, 5*time.Second)
    defer cancel()

    sigCtx, stopSig := signal.NotifyContext(ctx)
    defer stopSig()

    var wg sync.WaitGroup
    var mu sync.RWMutex
    var once sync.Once
    cond := sync.NewCond(&mu)
    sem := semaphore.NewWeighted(4)

    t := time.NewTimer(2 * time.Second)
    defer t.Stop()
    tk := time.NewTicker(500 * time.Millisecond)
    defer tk.Stop()

    time.Sleep(10 * time.Millisecond)
    _ = time.After(time.Second)
    time.AfterFunc(3*time.Second, flush)
    _ = time.Tick(time.Minute)

    once.Do(initSubsystem)
    mu.Lock()
    mu.Unlock()
    mu.RLock()
    mu.RUnlock()
    _ = sem.Acquire(ctx, 1)
    sem.Release(1)

    wg.Add(1)
    go func() {
        defer wg.Done()
        cond.Wait()
    }()
    go processBatch(ctx)

    select {
    case job := <-jobs:
        out <- job
    case <-sigCtx.Done():
        if err := sigCtx.Err(); err != nil {
            if errors.Is(err, context.DeadlineExceeded) {
                return err
            }
        }
    }

    wg.Wait()

    g, gCtx := errgroup.WithContext(ctx)
    g.Go(func() error {
        if gCtx.Err() != nil {
            return gCtx.Err()
        }
        return nil
    })
    if err := g.Wait(); err != nil {
        return err
    }
    return nil
}
"""
    rows = extract_temporal_verbs("go", go_src)
    verbs_found = {r["verb"] for r in rows}
    assert verbs_found == set(TEMPORAL_VERBS)

    by_verb: dict[str, list[dict]] = {}
    for r in rows:
        by_verb.setdefault(r["verb"], []).append(r)

    # defer
    defer_srcs = [r["source_verb"] for r in by_verb["defer"]]
    assert defer_srcs == [
        "time.NewTimer",
        "time.NewTicker",
        "time.Sleep",
        "time.After",
        "time.AfterFunc",
        "time.Tick",
    ]
    assert by_verb["defer"][0]["token"] == "t"
    assert by_verb["defer"][0]["timing"] == "2 * time.Second"
    assert by_verb["defer"][4]["target"] == "flush"

    # await_event
    await_srcs = [(r["source_verb"], r["target"]) for r in by_verb["await_event"]]
    assert ("signal.NotifyContext", "ctx") in await_srcs
    assert ("Cond.Wait", "cond") in await_srcs
    assert ("select", None) in await_srcs
    assert ("chan_recv", "jobs") in await_srcs
    assert ("chan_recv", "sigCtx.Done()") in await_srcs
    # Channel send `out <- job` and type decls `<-chan` / `chan<-` must NOT appear!
    assert all(r["target"] != "job" for r in by_verb["await_event"])

    # serialise
    ser_pairs = [(r["source_verb"], r["target"], r["detail"]) for r in by_verb["serialise"]]
    assert ("Once.Do", "once", "once") in ser_pairs
    assert ("Mutex.Lock", "mu", "acquire") in ser_pairs
    assert ("Mutex.Unlock", "mu", "release") in ser_pairs
    assert ("RWMutex.RLock", "mu", "acquire_read") in ser_pairs
    assert ("RWMutex.RUnlock", "mu", "release_read") in ser_pairs
    assert ("semaphore.Acquire", "sem", "acquire") in ser_pairs
    assert ("semaphore.Release", "sem", "release") in ser_pairs

    # spawn_detached
    spawn_pairs = [(r["source_verb"], r["target"]) for r in by_verb["spawn_detached"]]
    assert spawn_pairs == [("go", "func"), ("go", "processBatch"), ("errgroup.Go", "g")]

    # collect
    collect_pairs = [(r["source_verb"], r["target"], r["token"]) for r in by_verb["collect"]]
    assert collect_pairs == [("WaitGroup.Wait", "wg", "wg"), ("errgroup.Wait", "g", "g")]

    # cancel
    cancel_pairs = [(r["source_verb"], r["target"], r["token"]) for r in by_verb["cancel"]]
    assert ("ctx.cancel", "cancel", "cancel") in cancel_pairs
    assert ("ctx.cancel", "stopSig", "stopSig") in cancel_pairs
    assert ("Timer.Stop", "t", "t") in cancel_pairs
    assert ("Ticker.Stop", "tk", "tk") in cancel_pairs

    # step_guard
    guard_pairs = [(r["source_verb"], r["target"]) for r in by_verb["step_guard"]]
    assert ("ctx.Err", "sigCtx") in guard_pairs
    assert ("context_error_guard", "context.DeadlineExceeded") in guard_pairs
    assert ("ctx.Err", "gCtx") in guard_pairs
    assert ("errgroup.Wait_guard", "g") in guard_pairs


def test_go_exclusions_and_decoys_emit_zero_rows():
    """Documented exclusions, comments, and string literals must emit zero rows."""
    go_decoys = """package decoys

import (
    "bufio"
    "bytes"
    "net/http"
)

// go worker()
// time.Sleep(time.Second)
// mu.Lock(); wg.Wait(); cancel(); select {}; <-ch; ctx.Err()
/*
    go func() {
        time.After(time.Second)
        mu.Unlock()
        g.Wait()
    }()
*/

func cancel() {}

func ordinaryCode(c *http.Client, req *http.Request, ch chan<- int, ro <-chan int) error {
    var buf bytes.Buffer
    defer buf.Reset()
    resp, err := c.Do(req)
    if err != nil {
        return err
    }
    defer resp.Body.Close()

    ch <- 42
    _ = ro

    var scanner bufio.Scanner
    if err := scanner.Err(); err != nil {
        return err
    }

    var srv fakeServer
    srv.Stop()
    srv.Wait()

    msg1 := "go worker(); time.Sleep(1); mu.Lock(); wg.Wait(); cancel(); <-ch; ctx.Err()"
    msg2 := `
        select {
        case <-done:
        }
        go func() {}()
    `
    _ = msg1 + msg2
    return nil
}
"""
    assert extract_go_temporal_verbs(go_decoys) == []


def test_cics_and_go_produce_comparable_verb_profiles():
    """A CICS region and a Go service performing the same patterns emit matching verbs."""
    cobol = """
       PROCEDURE DIVISION.
           EXEC CICS ENQ RESOURCE('R') END-EXEC.
           EXEC CICS RUN TRANSID('W1') CHILD(WS-T) END-EXEC.
           EXEC CICS DELAY SECONDS(5) REQID('D1') END-EXEC.
           EXEC CICS FETCH CHILD(WS-T) END-EXEC.
           EXEC CICS CANCEL REQID('D1') END-EXEC.
           EXEC CICS DEQ RESOURCE('R') END-EXEC.
    """
    go_src = """package svc
func handle(ctx context.Context) {
    ctx, cancel := context.WithCancel(ctx)
    defer cancel()
    var wg sync.WaitGroup
    mu.Lock()
    wg.Add(1)
    go work()
    time.Sleep(5 * time.Second)
    wg.Wait()
    mu.Unlock()
}
"""
    cics_verbs = {r["verb"] for r in map_cics_tasks_to_temporal_verbs(extract_cics_tasks(cobol))}
    go_verbs = {r["verb"] for r in extract_go_temporal_verbs(go_src)}
    expected = {"serialise", "spawn_detached", "defer", "collect", "cancel"}
    assert cics_verbs == expected
    assert go_verbs == expected


def test_go_extractor_scales_linearly_on_pathological_input():
    """Bounded regexes and single-pass shielding must stay linear on adversarial payloads."""
    evil = (
        "a" * 20000
        + "\n"
        + "time.Sleep("
        + "(" * 500
        + "x" * 2000
        + "\n"
        + "go " * 500
        + "\n"
        + "<-" * 500
        + "\n"
        + "a.b.c.d.e.f.g.h.Wait()\n" * 200
    )
    assert_cpu_below(
        lambda: extract_go_temporal_verbs(evil),
        REDOS_LIMIT_S,
        what="go temporal_verbs pathological input",
    )


# ==============================================================================
# 4. Parity dialects: Python, Java, JS/TS, C/C++, C#, Rust, AGC assembly
# ==============================================================================


def test_python_emits_all_seven_verbs_and_ignores_decoys():
    py_src = """
import asyncio
import threading
import time

# time.sleep(1); asyncio.create_task(foo())
DOC = '''
threading.Thread(target=x)
task.cancel()
'''

async def run():
    mu = threading.Lock()
    stop_event = asyncio.Event()
    time.sleep(0.5)
    await asyncio.sleep(1.0)
    t_timer = threading.Timer(5.0, flush)
    with mu:
        mu.acquire()
        mu.release()
    task = asyncio.create_task(worker())
    await asyncio.wait_for(stop_event.wait(), 2.0)
    await asyncio.gather(task)
    task.cancel()
    try:
        if task.cancelled() or stop_event.is_set():
            return
    except asyncio.CancelledError:
        return
    # Decoy: str.join must NOT emit collect
    s = ",".join(["a", "b"])
    return s
"""
    rows = extract_temporal_verbs("python", py_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert all(r["target"] != '","' for r in rows)
    assert any(r["source_verb"] == "threading.Timer" and r["token"] == "t_timer" for r in rows)
    assert any(r["source_verb"] == "Task.cancel" and r["token"] == "task" for r in rows)


def test_java_emits_all_seven_verbs_and_ignores_comments():
    java_src = """
// Thread.sleep(100); synchronized (x) {}
class Svc {
    void run(ScheduledExecutorService exec, ReentrantLock lock, CountDownLatch latch) throws Exception {
        Thread.sleep(50);
        TimeUnit.SECONDS.sleep(1);
        exec.schedule(this::tick, 10, TimeUnit.SECONDS);
        synchronized (this) {
            lock.lock();
            lock.unlock();
        }
        Future<?> fut = exec.submit(this::work);
        CompletableFuture.runAsync(this::bg);
        latch.await();
        fut.get();
        CompletableFuture.allOf();
        fut.cancel(true);
        if (Thread.currentThread().isInterrupted() || fut.isCancelled()) {
            return;
        }
        try {
            exec.awaitTermination(5, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            exec.shutdownNow();
        }
    }
}
"""
    rows = extract_temporal_verbs("java", java_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert any(r["source_verb"] == "synchronized" for r in rows)
    assert any(r["source_verb"] == "Future.cancel" and r["token"] == "fut" for r in rows)


def test_javascript_emits_all_seven_verbs_and_ignores_templates():
    js_src = """
// setTimeout(fn, 10); new Worker("a.js")
const decoy = `setInterval(x, 5); Promise.all([]); clearTimeout(id);`;
async function run(el) {
    const id = setTimeout(onTick, 250);
    const ctrl = new AbortController();
    el.addEventListener("click", onClick);
    await navigator.locks.request("acct", async () => {});
    const worker = new Worker("bg.js");
    await Promise.all([p1, p2]);
    clearTimeout(id);
    ctrl.abort();
    if (ctrl.signal.aborted) {
        ctrl.signal.throwIfAborted();
    }
    worker.terminate();
}
"""
    rows = extract_temporal_verbs("javascript", js_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert any(r["source_verb"] == "setTimeout" and r["token"] == "id" and r["timing"] == "250" for r in rows)
    assert any(r["source_verb"] == "clearTimeout" and r["token"] == "id" for r in rows)
    assert any(r["source_verb"] == "AbortController.abort" and r["token"] == "ctrl" for r in rows)


def test_c_cpp_emits_all_seven_verbs_and_ignores_comments():
    cpp_src = """
/* pthread_create(&t, NULL, fn, NULL); sleep(5); */
void run(std::stop_token st, std::stop_source ss, std::condition_variable& cv, std::mutex& mu) {
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
    sleep(1);
    {
        std::lock_guard<std::mutex> g(mu);
        cv.wait(ul);
    }
    pthread_t tid;
    pthread_create(&tid, NULL, worker, NULL);
    pthread_join(tid, NULL);
    pthread_cancel(tid);
    ss.request_stop();
    if (st.stop_requested() || err == ETIMEDOUT) {
        return;
    }
}
"""
    rows = extract_temporal_verbs("c_cpp", cpp_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert any(r["source_verb"] == "pthread_create" and r["token"] == "&tid" for r in rows)
    assert any(r["source_verb"] == "pthread_join" and r["token"] == "tid" for r in rows)


def test_csharp_emits_all_seven_verbs():
    cs_src = """
// Task.Delay(10); lock (gate) {}
async Task RunAsync(CancellationTokenSource cts, SemaphoreSlim sem) {
    await Task.Delay(100);
    lock (_gate) { }
    await sem.WaitAsync();
    sem.Release();
    var t1 = Task.Run(() => Work());
    await Task.WhenAny(t1);
    await Task.WhenAll(t1);
    cts.Cancel();
    try {
        cts.Token.ThrowIfCancellationRequested();
    } catch (OperationCanceledException) {
        return;
    }
}
"""
    rows = extract_temporal_verbs("csharp", cs_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)


def test_rust_emits_all_seven_verbs_and_handles_lifetimes():
    rs_src = """
// tokio::spawn(async {}); tokio::time::sleep(d);
async fn run<'a>(mu: &'a Mutex<u32>, rx: &mut Receiver<u32>, tok: CancellationToken) {
    tokio::time::sleep(Duration::from_secs(1)).await;
    let _g = mu.lock().unwrap();
    let handle = tokio::spawn(async move { 1 });
    tokio::select! {
        _ = rx.recv() => {}
    }
    let _ = tokio::join!(a, b);
    handle.abort();
    tok.cancel();
    if tok.is_cancelled() {
        let _ = tokio::time::timeout(Duration::from_secs(2), work()).await;
    }
}
"""
    rows = extract_temporal_verbs("rust", rs_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert any(r["source_verb"] == "JoinHandle.abort" and r["token"] == "handle" for r in rows)


def test_agc_assembly_emits_all_seven_verbs_and_ignores_comments():
    agc_src = """
# TC WAITLIST  (comment must be ignored)
# INHINT
START   INHINT                  # enter critical section
        CA      TEN
        TC      WAITLIST        # defer interrupt task
        TC      FINDVAC         # spawn executive job
        TC      JOBSLEEP        # await wake event
        RELINT                  # exit critical section
        CCS     NEWJOB          # preemption step guard
        TC      KILLTASK        # cancel waitlist task
        TC      ENDOFJOB        # reclaim job slot
"""
    rows = extract_temporal_verbs("agc_assembly", agc_src)
    assert {r["verb"] for r in rows} == set(TEMPORAL_VERBS)
    assert [(r["verb"], r["source_verb"], r["detail"]) for r in rows] == [
        ("serialise", "INHINT", "acquire"),
        ("defer", "WAITLIST", None),
        ("spawn_detached", "FINDVAC", None),
        ("await_event", "JOBSLEEP", None),
        ("serialise", "RELINT", "release"),
        ("step_guard", "CCS NEWJOB", None),
        ("cancel", "KILLTASK", None),
        ("collect", "ENDOFJOB", None),
    ]
