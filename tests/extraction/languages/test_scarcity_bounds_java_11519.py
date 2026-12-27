"""Strict extraction tests for Java scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def test_java_dialect_declared_at_top_level():
    java_def = LANGUAGE_DEFINITIONS["java"]
    assert java_def.get("scarcity_bounds_dialect") == "java"
    assert "scarcity_bounds_dialect" not in java_def["rules"]


def test_java_all_six_bound_kinds_numeric_and_units():
    code = """class Worker {
    static final int MAX_RETRIES = 3;
    static final int MAX_ITERATIONS = 50;

    void init() throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(8);
        Semaphore sem = new Semaphore(4);
        BlockingQueue<String> q = new ArrayBlockingQueue<>(100);
        client.connectTimeout(Duration.ofMillis(200));
        future.get(5, TimeUnit.SECONDS);
        scheduler.scheduleAtFixedRate(task, 0, 15, TimeUnit.SECONDS);
    }
}
"""
    bounds = extract_scarcity_bounds("java", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("retry", "MAX_RETRIES", "3", None, False) in summary
    assert ("iteration", "MAX_ITERATIONS", "50", None, False) in summary
    assert ("pool", "Executors.newFixedThreadPool", "8", None, False) in summary
    assert ("pool", "Semaphore", "4", None, False) in summary
    assert ("queue", "ArrayBlockingQueue", "100", None, False) in summary
    assert ("timeout", "connectTimeout", "Duration.ofMillis(200)", "Millis", False) in summary
    assert ("timeout", "get", "5", "TimeUnit.SECONDS", False) in summary
    assert ("interval", "scheduleAtFixedRate", "15", "TimeUnit.SECONDS", False) in summary


def test_java_symbolic_bounds_and_thread_pool_executor():
    code = """class PoolConfig {
    void build(Config cfg) {
        new ThreadPoolExecutor(core, cfg.maxThreads, keepAlive, TimeUnit.SECONDS, new LinkedBlockingQueue<>(queueCap));
        Executors.newFixedThreadPool(Runtime.getRuntime().availableProcessors());
        builder.readTimeout(Duration.ofSeconds(cfg.readSec));
    }
}
"""
    bounds = extract_scarcity_bounds("java", code)
    by_construct = {b["construct"]: b for b in bounds}
    assert by_construct["ThreadPoolExecutor"]["bound_kind"] == "pool"
    assert by_construct["ThreadPoolExecutor"]["literal"] == "cfg.maxThreads"
    assert by_construct["ThreadPoolExecutor"]["symbolic"] is True
    assert by_construct["ThreadPoolExecutor.keepAlive"]["bound_kind"] == "timeout"
    assert by_construct["ThreadPoolExecutor.keepAlive"]["unit"] == "TimeUnit.SECONDS"
    assert by_construct["ThreadPoolExecutor.keepAlive"]["symbolic"] is True
    assert by_construct["LinkedBlockingQueue"]["bound_kind"] == "queue"
    assert by_construct["LinkedBlockingQueue"]["literal"] == "queueCap"
    assert by_construct["LinkedBlockingQueue"]["symbolic"] is True
    assert by_construct["Executors.newFixedThreadPool"]["symbolic"] is True
    assert by_construct["readTimeout"]["unit"] == "Seconds"
    assert by_construct["readTimeout"]["symbolic"] is True


def test_java_exclusions_strings_comments_and_comparisons():
    code = '''class Ignored {
    // Executors.newFixedThreadPool(8);
    /* new Semaphore(4); */
    void f() {
        int x = 3;
        String s = "Executors.newFixedThreadPool(8) MAX_RETRIES = 3";
        String tb = """
            new ArrayBlockingQueue<>(100);
            future.get(5, TimeUnit.SECONDS);
            """;
        if (maxRetries == 3 || maxRetries != 5) {
            return;
        }
        new LinkedBlockingQueue<>();
    }
}
'''
    assert extract_scarcity_bounds("java", code) == []


@pytest.mark.parametrize(
    "payload",
    [
        "new ArrayBlockingQueue<" + "A," * 2_000 + ">(10)",
        "maxRetries = " + " " * 20_000 + "3;",
        "Executors.newFixedThreadPool(" + "(" * 5_000,
    ],
    ids=["deep_generics", "long_spaces", "unclosed_parens"],
)
def test_java_redos_linear_scaling(payload):
    t0 = time.process_time()
    extract_scarcity_bounds("java", payload)
    assert time.process_time() - t0 < 0.25
