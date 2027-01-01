"""#12197 slice 3: `thread_sleeps` for ruby, php, kotlin and swift.

The class: a call whose time limit or delay is an argument at its invocation (a sleep, a timed wait, a scheduled
deferral, a limit around a block). Each language lists plants that count and neighbours that stay silent.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from family_planted_runner import run_snippet  # noqa: E402

from gitgalaxy.core.yield_topology import _NON_BLOCKING_SLEEP_BY_LANG
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# a function around each line, as the scan sees one
WRAP = {
    "ruby": ("def f\n  ", "\nend\n"),
    "php": ("<?php\nfunction f() {\n  ", "\n}\n"),
    "kotlin": ("fun f() {\n  ", "\n}\n"),
    "swift": ("func f() throws {\n  ", "\n}\n"),
}

SITES = {
    "ruby": {
        "sleep": ["mutex.sleep(5)", "Async::Task.current.sleep 1"],
        "timed_wait": [
            "queue.push(item, timeout: 3)",
            "worker_thread.join(shutdown_timeout)",
            "payload = future.value(5)",
            "semaphore.try_acquire(1, 5)",
            "socket.wait_readable(5)",
            "IO.select([reader], nil, nil, 5)",
            "Timeout.timeout(5) { fetch }",
            "Timeout::timeout(limit) { fetch }",
            "task.with_timeout(2) { fetch }",
        ],
        "timer": [
            "EM::Timer.new(2) { ping }",
            "EventMachine::PeriodicTimer.new(5) { ping }",
            "ReportJob.perform_in(60, account_id)",
            "ReportJob.set(wait: 5.minutes).perform_later",
            "UserMailer.welcome.deliver_later(wait: 1.hour)",
        ],
    },
    "php": {
        "sleep": ["Sleep::usleep(500);", "Amp\\delay(1.5);", "delay(2);"],
        "timed_wait": [
            "stream_select($read, $write, $except, 5);",
            "socket_select($read, $write, $except, $seconds);",
        ],
        "timer": [
            "Loop::delay(1000, $callback);",
            "EventLoop::repeat(0.5, $callback);",
            "$loop->delay(500, $callback);",
            "swoole_timer_tick(1000, $callback);",
            "Timer::add(1.5, $callback);",
            "$watcher = new EvTimer(2.0, 0, $callback);",
            "SendReport::dispatch($id)->delay(now()->addMinutes(5));",
            "Mail::to($user)->later(now()->addMinutes(5), $mail);",
            "Queue::later(60, $job);",
        ],
    },
    "kotlin": {
        "sleep": ["SystemClock.sleep(50)", "sleep(100)", "Mono.delay(Duration.ofSeconds(1))"],
        "timed_wait": [
            "latch.await(1, SECONDS)",
            "val body = future.get(5, TimeUnit.SECONDS)",
            "worker.join(shutdownTimeout)",
            "monitor.wait(100)",
            "condition.awaitNanos(budget)",
            "worker.timedJoin(unit, 5)",
            "withTimeout(500) { fetch() }",
            "val body = withTimeoutOrNull<String>(1.seconds) { fetch() }",
            "onTimeout(1000) { retry() }",
            "val body = mono.block(Duration.ofSeconds(3))",
        ],
        "timer": [
            "mainHandler.postDelayed({ refreshUi() }, 300L)",
            "handler.sendEmptyMessageDelayed(MSG_POLL, 250)",
            "val countdown = object : CountDownTimer(3000, 1000) {}",
            "val ticks = ticker(delayMillis = 100)",
            "alarms.setExact(AlarmManager.RTC, at, intent)",
            "Observable.interval(1, TimeUnit.SECONDS)",
            "flux.delayElements(Duration.ofMillis(10))",
        ],
    },
    "swift": {
        "sleep": ["usleep(200)"],
        "timed_wait": [
            "await fulfillment(of: [done], timeout: 2)",
            "button.waitForNonExistence(timeout: 3)",
            "lock.lock(before: Date(timeIntervalSinceNow: 1))",
            "condition.lock(whenCondition: 1, before: deadline)",
            "CFRunLoopRunInMode(.defaultMode, 0.1, false)",
            "pthread_cond_timedwait(&cond, &mutex, &spec)",
            "sem_timedwait(gate, &spec)",
            "publisher.timeout(.seconds(5), scheduler: queue)",
        ],
        "timer": [
            "let t = Timer(timeInterval: 2, repeats: false) { _ in }",
            "let ticks = Timer.publish(every: 1, on: .main, in: .common)",
            "CFRunLoopTimerCreateWithHandler(nil, start, 1, 0, 0, handler)",
            "eventLoop.scheduleTask(in: .seconds(1)) { ping() }",
            "eventLoop.scheduleRepeatedAsyncTask(initialDelay: d, delay: d) { t in ping() }",
            "publisher.delay(for: 2, scheduler: queue)",
            "let pause = SKAction.wait(forDuration: 1)",
        ],
    },
}

# neighbours: an untimed wait, a timeout that only configures, a cancel, a clock read, a declaration
NOT_SITES = {
    "ruby": [
        "worker_thread.join",
        "ready_cond.wait(state_mutex)",
        "queue.push(item)",
        "http.read_timeout = 15",
        "def with_timeout(seconds); end",
        "result = future.value",
        "name = field.value(0)",
        "semaphore.try_acquire(1)",
        "IO.select([reader], nil, nil, nil)",
        "IO.select([reader])",
        "socket.wait_readable",
        "Process.clock_gettime(Process::CLOCK_MONOTONIC)",
    ],
    "php": [
        "curl_setopt($ch, CURLOPT_TIMEOUT, 10);",
        "stream_select($read, $write, $except, 0);",
        "stream_select($read, $write, $except, null);",
        "function delay($ms) { }",
        "$policy->delay($attempt);",
        "Loop::cancelTimer($timer);",
        "pcntl_waitpid($pid, $status);",
    ],
    "kotlin": [
        "job.join()",
        "deferred.await()",
        "monitor.wait()",
        "client.connectTimeout = 5",
        "fun withTimeout(limit: Long) = Unit",
        "fun postDelayed(task: Runnable, ms: Long) = Unit",
        "val item = map.get(key)",
        "retryTimer.cancel()",
    ],
    "swift": [
        "group.wait()",
        "lock.lock()",
        "var request = URLRequest(url: url, timeoutInterval: 30)",
        "publisher.debounce(for: .seconds(1), scheduler: queue)",
        "timer.invalidate()",
        "publisher.delay(1)",
    ],
}

# dual ruling (2026-12-11): a timer call is also concurrency
TIMER_SAMPLES = {
    "ruby": ["EM::Timer.new(2) { ping }", "EventMachine.add_periodic_timer(5) { ping }"],
    "php": ["EventLoop::repeat(0.5, $callback);", "swoole_timer_tick(1000, $callback);", "Timer::add(1.5, $cb);"],
    "kotlin": ["mainHandler.postDelayed({ refreshUi() }, 300L)", "val t = object : CountDownTimer(3000, 1000) {}"],
    "swift": ["let t = Timer(timeInterval: 2, repeats: false) { _ in }", "eventLoop.scheduleTask(in: .seconds(1)) {}"],
}


def _hits(lang, family, line):
    head, tail = WRAP[lang]
    return run_snippet(lang, family, head + line + tail)


@pytest.mark.parametrize("lang,line", [(g, s) for g, by in SITES.items() for lines in by.values() for s in lines])
def test_a_time_limit_or_delay_counts_once(lang, line):
    assert _hits(lang, "thread_sleeps", line) == 1


@pytest.mark.parametrize("lang,line", [(g, s) for g, lines in NOT_SITES.items() for s in lines])
def test_a_neighbour_without_a_limit_stays_silent(lang, line):
    assert _hits(lang, "thread_sleeps", line) == 0


@pytest.mark.parametrize("lang,line", [(g, s) for g, lines in TIMER_SAMPLES.items() for s in lines])
def test_a_timer_call_is_also_concurrency(lang, line):
    assert _hits(lang, "thread_sleeps", line) == 1
    assert _hits(lang, "concurrency", line) >= 1


# calls that schedule and return at once, so they hold no lock while the time passes (#12434)
NON_BLOCKING = {
    **TIMER_SAMPLES,
    "ruby": [*TIMER_SAMPLES["ruby"], "Job.perform_in(5, 1)", "Job.set(wait: 5.minutes).perform_later"],
    "php": [*TIMER_SAMPLES["php"], "$job->delay(now()->addMinutes(5));", "Queue::later(5, $job);"],
}


@pytest.mark.parametrize("lang,line", [(g, s) for g, lines in NON_BLOCKING.items() for s in lines])
def test_a_scheduled_call_is_not_a_blocking_sleep(lang, line):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["thread_sleeps"]
    assert rule.search(line)
    assert not rule.search(_NON_BLOCKING_SLEEP_BY_LANG[lang].sub(" ", line))
