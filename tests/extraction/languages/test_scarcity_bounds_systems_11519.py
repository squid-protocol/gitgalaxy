"""Strict extraction tests for C, C++, C#, and Rust scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


@pytest.mark.parametrize(
    "lang,dialect",
    [("c", "c_cpp"), ("cpp", "c_cpp"), ("csharp", "csharp"), ("rust", "rust")],
)
def test_systems_dialects_declared_at_top_level(lang, dialect):
    lang_def = LANGUAGE_DEFINITIONS[lang]
    assert lang_def.get("scarcity_bounds_dialect") == dialect
    assert "scarcity_bounds_dialect" not in lang_def["rules"]


def test_c_and_cpp_bounds_numeric_units_and_symbolic():
    code = """#define MAX_THREADS 16
#define MAX_RETRIES 3
#define MAX_ITERATIONS 100
#define POLL_INTERVAL 500

void run(int fd, int epfd, int max_q) {
    sem_init(&sem, 0, 8);
    listen(fd, max_q);
    epoll_wait(epfd, events, 64, 250);
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    cv.wait_for(lk, 5s);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 30);
    // sem_init(&sem, 0, 99);
    const char *s = "listen(fd, 128)";
}
"""
    bounds = extract_scarcity_bounds("c_cpp", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("pool", "MAX_THREADS", "16", None, False) in summary
    assert ("retry", "MAX_RETRIES", "3", None, False) in summary
    assert ("iteration", "MAX_ITERATIONS", "100", None, False) in summary
    assert ("interval", "POLL_INTERVAL", "500", None, False) in summary
    assert ("pool", "sem_init", "8", None, False) in summary
    assert ("queue", "listen", "max_q", None, True) in summary
    assert ("iteration", "epoll_wait.maxevents", "64", None, False) in summary
    assert ("timeout", "epoll_wait", "250", None, False) in summary
    assert (
        "timeout",
        "std::this_thread::sleep_for",
        "std::chrono::milliseconds(200)",
        "milliseconds",
        False,
    ) in summary
    assert ("timeout", "wait_for", "5s", "s", False) in summary
    assert ("timeout", "CURLOPT_TIMEOUT", "30", None, False) in summary
    assert all(b["literal"] not in ("99", "128") for b in bounds)


def test_csharp_bounds_numeric_timespan_and_symbolic():
    code = """class Worker {
    async Task Run(Config cfg) {
        var sem = new SemaphoreSlim(1, 8);
        var ch = Channel.CreateBounded<string>(64);
        await Task.Delay(TimeSpan.FromMilliseconds(200));
        using var timer = new PeriodicTimer(TimeSpan.FromSeconds(cfg.TickSec));
        Policy.Handle<Exception>().RetryAsync(3);
        var opts = new ParallelOptions { MaxDegreeOfParallelism = cfg.Workers };
        var maxIterations = 25;
        // Task.Delay(999);
        var s = "new SemaphoreSlim(1, 99)";
    }
}
"""
    bounds = extract_scarcity_bounds("csharp", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("pool", "SemaphoreSlim", "8", None, False) in summary
    assert ("queue", "Channel.CreateBounded", "64", None, False) in summary
    assert ("timeout", "Task.Delay", "TimeSpan.FromMilliseconds(200)", "Milliseconds", False) in summary
    assert ("interval", "PeriodicTimer", "TimeSpan.FromSeconds(cfg.TickSec)", "Seconds", True) in summary
    assert ("retry", "RetryAsync", "3", None, False) in summary
    assert ("pool", "MaxDegreeOfParallelism", "cfg.Workers", None, True) in summary
    assert all(b["literal"] not in ("999", "99") for b in bounds)


def test_rust_bounds_numeric_duration_and_symbolic():
    code = """const MAX_RETRIES: usize = 3;
const MAX_ITERATIONS: usize = 50;

async fn run(cfg: &Config) {
    let sem = Semaphore::new(8);
    let (tx, rx) = mpsc::channel(64);
    tokio::time::timeout(Duration::from_secs(5), work()).await;
    let mut tick = tokio::time::interval(Duration::from_millis(cfg.tick_ms));
    let rt = Builder::new_multi_thread().worker_threads(cfg.workers).build();
    // Semaphore::new(99);
    let s = "mpsc::channel(128)";
}
"""
    bounds = extract_scarcity_bounds("rust", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("retry", "MAX_RETRIES", "3", None, False) not in summary  # typed const has `: usize = 3` (type ignored)
    assert ("pool", "Semaphore::new", "8", None, False) in summary
    assert ("queue", "mpsc::channel", "64", None, False) in summary
    assert ("timeout", "tokio::time::timeout", "Duration::from_secs(5)", "secs", False) in summary
    assert ("interval", "tokio::time::interval", "Duration::from_millis(cfg.tick_ms)", "millis", True) in summary
    assert ("pool", "worker_threads", "cfg.workers", None, True) in summary
    assert all(b["literal"] not in ("99", "128", "usize") for b in bounds)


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
def test_c_cpp_interval_names_are_read_in_all_spellings_12580(stem):
    upper = f"{stem.upper()}_INTERVAL"
    snake = f"{stem}_interval"
    camel = f"{stem}Interval"
    code = f"#define {upper} 30\nint {snake} = 5;\nint {camel} = 10;\nconst int {upper} = 15;\n"
    rows = [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("c_cpp", code)]
    assert rows == [
        ("interval", upper, 1),
        ("interval", snake, 2),
        ("interval", camel, 3),
        ("interval", upper, 4),
    ]


@pytest.mark.parametrize("stem", _INTERVAL_STEMS)
def test_csharp_interval_names_are_read_12580(stem):
    pascal = f"{stem.capitalize()}Interval"
    code = f"class C {{ public TimeSpan {pascal} = TimeSpan.FromSeconds(30); }}\n"
    rows = [(r["bound_kind"], r["construct"], r["unit"], r["line"]) for r in extract_scarcity_bounds("csharp", code)]
    assert rows == [("interval", pascal, "Seconds", 1)]


@pytest.mark.parametrize("stem", _INTERVAL_STEMS)
def test_rust_interval_names_are_read_in_both_spellings_12580(stem):
    upper = f"{stem.upper()}_INTERVAL"
    snake = f"{stem}_interval"
    code = f"let {upper} = Duration::from_secs(30);\nlet cfg = Cfg {{ {snake}: Duration::from_millis(500) }};\n"
    rows = [(r["bound_kind"], r["construct"], r["unit"], r["line"]) for r in extract_scarcity_bounds("rust", code)]
    assert rows == [
        ("interval", upper, "secs", 1),
        ("interval", snake, "millis", 2),
    ]


@pytest.mark.parametrize(
    "dialect,code",
    [
        (
            "c_cpp",
            "#define TARGET_UPDATE_INTERVAL 10000\nint target_update_interval = 10000;\nint valCheckInterval = 1;\n",
        ),
        ("c_cpp", "if (update_interval == 5) return;\n// SCAN_INTERVAL = 30\n"),
        ("csharp", "class C { public int TargetUpdateInterval = 10000; public double ValCheckInterval = 1.0; }\n"),
        ("csharp", "if (UpdateInterval == 5) return;\n// ScanInterval = 30;\n"),
        (
            "rust",
            "let target_update_interval = 10000;\nlet val_check_interval = 1.0;\nlet TARGET_UPDATE_INTERVAL = 10000;\n",
        ),
        ("rust", "if update_interval == 5 { return; }\n// SCAN_INTERVAL = 30\n"),
    ],
    ids=[
        "ccpp_prefixed",
        "ccpp_cmp_and_comment",
        "csharp_prefixed",
        "csharp_cmp_and_comment",
        "rust_prefixed",
        "rust_cmp_and_comment",
    ],
)
def test_systems_interval_lookalikes_are_not_periods_12580(dialect, code):
    assert extract_scarcity_bounds(dialect, code) == []


def test_systems_keepalive_variants_12580():
    ccpp = "#define KEEP_ALIVE_INTERVAL 30\nint keep_alive_interval = 5;\nint keepAliveInterval = 10;\n"
    assert [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("c_cpp", ccpp)] == [
        ("interval", "KEEP_ALIVE_INTERVAL", 1),
        ("interval", "keep_alive_interval", 2),
        ("interval", "keepAliveInterval", 3),
    ]
    cs = "class C { public TimeSpan KeepAliveInterval = TimeSpan.FromSeconds(15); }\n"
    assert [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("csharp", cs)] == [
        ("interval", "KeepAliveInterval", 1),
    ]
    rs = "let KEEP_ALIVE_INTERVAL = Duration::from_secs(30);\nlet cfg = Cfg { keep_alive_interval: Duration::from_secs(5) };\n"
    assert [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("rust", rs)] == [
        ("interval", "KEEP_ALIVE_INTERVAL", 1),
        ("interval", "keep_alive_interval", 2),
    ]


@pytest.mark.parametrize(
    "dialect,payload",
    [
        ("c_cpp", "sem_init(&s, 0, " + "1" * 20_000 + ")"),
        ("csharp", "Channel.CreateBounded<" + "A," * 2_000 + ">(10)"),
        ("rust", "tokio::time::timeout(" + "(" * 5_000),
    ],
    ids=["ccpp_digits", "csharp_generics", "rust_parens"],
)
def test_systems_redos_linear_scaling(dialect, payload):
    t0 = time.process_time()
    extract_scarcity_bounds(dialect, payload)
    assert time.process_time() - t0 < 0.25
