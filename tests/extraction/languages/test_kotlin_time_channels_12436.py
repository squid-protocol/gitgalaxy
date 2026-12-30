"""Kotlin's scarcity bounds and temporal verbs (#12436)."""

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.core.temporal_verbs import extract_temporal_verbs
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from tests._timing import assert_scales_linearly


def _bounds(code):
    return [
        (b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"])
        for b in extract_scarcity_bounds("kotlin", code)
    ]


def _verbs(code):
    return [(v["verb"], v["source_verb"], v["target"], v["timing"]) for v in extract_temporal_verbs("kotlin", code)]


def test_kotlin_declares_both_dialects_outside_its_rules():
    kotlin = LANGUAGE_DEFINITIONS["kotlin"]
    for key in ("scarcity_bounds_dialect", "temporal_verbs_dialect"):
        assert kotlin[key] == "kotlin"
        assert key not in kotlin["rules"]


def test_okhttps_three_default_timeouts_and_not_its_no_limit_zero():
    # OkHttpClient.Builder, as shipped: 0 means "no timeout" there.
    code = """class Builder {
    internal var callTimeout = 0
    internal var connectTimeout = 10_000
    internal var readTimeout = 10_000
    internal var writeTimeout = 10_000
    internal var pingInterval = 0
}
"""
    rows = extract_scarcity_bounds("kotlin", code)
    assert [(r["bound_kind"], r["construct"], r["literal"], r["line"]) for r in rows] == [
        ("timeout", "connectTimeout", "10_000", 3),
        ("timeout", "readTimeout", "10_000", 4),
        ("timeout", "writeTimeout", "10_000", 5),
    ]


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("delay(500)", ("timeout", "delay", "500", None, False)),
        ("withTimeout(5.seconds) { f() }", ("timeout", "withTimeout", "5.seconds", "seconds", False)),
        (
            "withTimeoutOrNull(limit.milliseconds) { f() }",
            ("timeout", "withTimeoutOrNull", "limit.milliseconds", "milliseconds", True),
        ),
        ("withTimeout(timeMillis = 250L) { f() }", ("timeout", "withTimeout", "250L", None, False)),
        ("latch.await(5, TimeUnit.SECONDS)", ("timeout", "await", "5", "TimeUnit.SECONDS", False)),
        ("queue.poll(5, SECONDS)", ("timeout", "poll", "5", "TimeUnit.SECONDS", False)),
        ("sem.tryAcquire(1, 30, SECONDS)", ("timeout", "tryAcquire", "30", "TimeUnit.SECONDS", False)),
        (
            "builder.readTimeout(Duration.ofSeconds(5))",
            ("timeout", "readTimeout", "Duration.ofSeconds(5)", "Seconds", False),
        ),
        ("b.apply { connectTimeout(10, SECONDS) }", ("timeout", "connectTimeout", "10", "TimeUnit.SECONDS", False)),
        ("fun wait(timeout: Long = 2_000) {}", ("timeout", "timeout", "2_000", None, False)),
        ("const val MAX_RETRIES: Int = 3", ("retry", "MAX_RETRIES", "3", None, False)),
        ("val gate = Semaphore(permits = 4)", ("pool", "Semaphore", "4", None, False)),
        ("Dispatchers.IO.limitedParallelism(64)", ("pool", "limitedParallelism", "64", None, False)),
        ("Executors.newFixedThreadPool(8)", ("pool", "Executors.newFixedThreadPool", "8", None, False)),
        ("val q = ArrayBlockingQueue<Map<String, Int>>(100)", ("queue", "ArrayBlockingQueue", "100", None, False)),
        ("val c = Channel<Int>(capacity = 64)", ("queue", "Channel", "64", None, False)),
        (
            "ex.scheduleAtFixedRate(task, 0, 15, SECONDS)",
            ("interval", "scheduleAtFixedRate", "15", "TimeUnit.SECONDS", False),
        ),
        ("fixedRateTimer(name = n, period = 1000) { f() }", ("interval", "fixedRateTimer", "1000", None, False)),
    ],
)
def test_one_bound_each(code, expected):
    assert _bounds(code) == [expected]


@pytest.mark.parametrize(
    "code",
    [
        "fun delay(ms: Long) {}",
        "fun Builder.readTimeout(timeout: Long, unit: TimeUnit) {}",
        "class Channel(val name: String)",
        "animator.delay(200)",
        'log("withTimeout(500)")',
        "// delay(500)",
        '"""\n  delay(500) \\\n"""',
        "val c = Channel<Int>(Channel.UNLIMITED)",
        "private val timeout = Timeout()",
        "map.get(5)",
        "if (timeout == 5) f()",
    ],
)
def test_no_bound(code):
    assert _bounds(code) == []


_INTERVAL_STEMS = (
    "poll",
    "heartbeat",
    "refresh",
    "tick",
    "sync",
    "check",
    "flush",
    "update",
    "scan",
    "ping",
    "keepalive",
)


@pytest.mark.parametrize("stem", _INTERVAL_STEMS)
def test_kotlin_interval_names_are_read_in_both_spellings_12580(stem):
    camel = f"{stem}Interval"
    upper = f"{stem.upper()}_INTERVAL"
    code = f"const val {upper} = 30L\nvar {camel} = 5.seconds\n"
    rows = [(r["bound_kind"], r["construct"], r["unit"], r["line"]) for r in extract_scarcity_bounds("kotlin", code)]
    assert rows == [
        ("interval", upper, None, 1),
        ("interval", camel, "seconds", 2),
    ]


def test_kotlin_keepalive_and_unit_suffix_variants_12580():
    code = "const val KEEP_ALIVE_INTERVAL = 30L\nvar keepAliveIntervalMs = 5000L\nvar updateIntervalSeconds = 10\n"
    rows = [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("kotlin", code)]
    assert rows == [
        ("interval", "KEEP_ALIVE_INTERVAL", 1),
        ("interval", "keepAliveIntervalMs", 2),
        ("interval", "updateIntervalSeconds", 3),
    ]


@pytest.mark.parametrize(
    "code",
    [
        "val targetUpdateInterval = 10000\n",
        "val valCheckInterval = 1.0\n",
        "const val TARGET_UPDATE_INTERVAL = 10000\n",
        "var updateInterval = 0\n",
        "if (updateInterval == 5) f()\n",
        '// scanInterval = 30\nval s = "UPDATE_INTERVAL = 5"\n',
    ],
    ids=["step_count", "epoch_share", "upper_step_count", "zero_no_limit", "comparison", "comment_and_string"],
)
def test_kotlin_interval_lookalikes_are_not_periods_12580(code):
    assert extract_scarcity_bounds("kotlin", code) == []


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("delay(500)", ("defer", "delay", None, "500")),
        ("timer.schedule(delay = 10, period = 20) { f() }", ("defer", "ScheduledExecutor.schedule", None, "10")),
        ("executor.schedule({ f() }, 5, SECONDS)", ("defer", "ScheduledExecutor.schedule", None, "5")),
        ("scope.launch { f() }", ("spawn_detached", "launch", "scope", None)),
        ("launch(Dispatchers.IO) { f() }", ("spawn_detached", "launch", None, None)),
        ("async { f() }", ("spawn_detached", "async", None, None)),
        ("thread(name = n) { f() }", ("spawn_detached", "thread", None, None)),
        ("executor.submit<Int> { 1 }", ("spawn_detached", "Executor.submit", "executor", None)),
        ("user.await()", ("collect", "Deferred.await", "user", None)),
        ("second.await()", ("collect", "Deferred.await", "second", None)),
        ("latches[i].await()", ("await_event", "Condition.await", "latches", None)),
        ("jobs.joinAll()", ("collect", "joinAll", "jobs", None)),
        ("channel.receive()", ("await_event", "Channel.receive", "channel", None)),
        ("mutex.withLock { f() }", ("serialise", "Lock.withLock", "mutex", None)),
        ("lock.read { f() }", ("serialise", "ReadWriteLock.read", "lock", None)),
        ("synchronized(this) { f() }", ("serialise", "synchronized", "this", None)),
        ("gate.withPermit { f() }", ("serialise", "Semaphore.withPermit", "gate", None)),
        ("job.cancelAndJoin()", ("cancel", "Job.cancelAndJoin", "job", None)),
        ("viewModelScope.cancel()", ("cancel", "Job.cancel", "viewModelScope", None)),
        ("withTimeoutOrNull(5.seconds) { f() }", ("step_guard", "withTimeoutOrNull", None, "5.seconds")),
        (
            "try { f() } catch (e: CancellationException) { }",
            ("step_guard", "catch_temporal", "CancellationException", None),
        ),
        (
            "if (Thread.currentThread().isInterrupted) return",
            ("step_guard", "isInterrupted", "Thread.currentThread()", None),
        ),
        ("import kotlinx.coroutines.*\nwhile (isActive) f()", ("step_guard", "isActive", None, None)),
    ],
)
def test_one_verb_each(code, expected):
    assert _verbs(code) == [expected]


@pytest.mark.parametrize(
    "code",
    [
        "launcher.launch(intent)",  # an Android activity
        "callback.await(url)",
        "user.isActive",
        "while (isActive) f()",  # no coroutines in the file: some field
        "map.get(key)",
        "file.read(buffer)",
        "class Worker : Thread(name)",
        "fun launch(block: () -> Unit) {}",
        'println("launch { }")',
        "fun delay(ms: Long) {}\ndelay(5)",
        "subscription.cancel()",
    ],
)
def test_no_verb(code):
    assert _verbs(code) == []


def test_spawned_work_pairs_with_what_ends_it_by_name():
    code = "val work = scope.launch { f() }\nwork.cancel()\nval d = async { 1 }\nd.await()\n"
    rows = extract_temporal_verbs("kotlin", code)
    assert [(r["verb"], r["token"], r["line"]) for r in rows] == [
        ("spawn_detached", "work", 1),
        ("cancel", "work", 2),
        ("spawn_detached", "d", 3),
        ("collect", "d", 4),
    ]


@pytest.mark.parametrize(
    ("unit", "small"),  # a call that never closes costs its bounded argument scan each time: fewer show the slope
    [
        ("a.b.c.launch ( ", 6_000),
        ("withTimeout(", 6_000),
        ("val x: A<B<", 60_000),
        ("fun f", 60_000),
        ("var\tA\t" + "\t" * 239_990, 60_000),
        ("timeout" + " " * 239_990, 60_000),
        ("`", 60_000),
        ("isActive ", 60_000),
        ('"""', 60_000),
    ],
)
def test_hostile_input_is_read_in_linear_time(unit, small):
    def run(n):
        code = (unit * (n // len(unit) + 1))[:n]
        extract_scarcity_bounds("kotlin", code)
        extract_temporal_verbs("kotlin", code)

    assert_scales_linearly(run, small, small * 4)
