"""Strict extraction tests for JavaScript and TypeScript scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def test_js_and_ts_dialects_declared_at_top_level():
    for lang in ("javascript", "typescript"):
        lang_def = LANGUAGE_DEFINITIONS[lang]
        assert lang_def.get("scarcity_bounds_dialect") == "javascript", lang
        assert "scarcity_bounds_dialect" not in lang_def["rules"], lang


def test_js_ts_all_six_bound_kinds_numeric_and_multiline_callbacks():
    code = """const poolConfig = {
    maxPoolSize: 16,
    maxQueueSize: 256,
    maxRetries: 3,
    maxIterations: 40,
};

setTimeout(() => {
    cleanup();
}, 300);

setInterval(poll, 1000 * 60);
const sig = AbortSignal.timeout(5000);
const limit = pLimit(4);
"""
    bounds = extract_scarcity_bounds("javascript", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("pool", "maxPoolSize", "16", None, False) in summary
    assert ("queue", "maxQueueSize", "256", None, False) in summary
    assert ("retry", "maxRetries", "3", None, False) in summary
    assert ("iteration", "maxIterations", "40", None, False) in summary
    assert ("timeout", "setTimeout", "300", None, False) in summary
    assert ("interval", "setInterval", "1000 * 60", None, False) in summary
    assert ("timeout", "AbortSignal.timeout", "5000", None, False) in summary
    assert ("pool", "pLimit", "4", None, False) in summary


def test_js_ts_symbolic_bounds():
    code = """const cfg = {
    maxPoolSize: Number(process.env.POOL_SIZE),
    timeout: config.requestTimeout,
    pollInterval: DEFAULT_POLL_MS,
};
setTimeout(onExpire, delayMs);
"""
    bounds = extract_scarcity_bounds("javascript", code)
    by_construct = {b["construct"]: b for b in bounds}
    assert by_construct["maxPoolSize"]["symbolic"] is True
    assert by_construct["maxPoolSize"]["literal"] == "Number(process.env.POOL_SIZE)"
    assert by_construct["timeout"]["symbolic"] is True
    assert by_construct["pollInterval"]["symbolic"] is True
    assert by_construct["setTimeout"]["symbolic"] is True
    assert by_construct["setTimeout"]["literal"] == "delayMs"


def test_js_ts_exclusions_types_strings_comments_null_and_comparisons():
    code = """// setTimeout(fn, 300)
/* setInterval(fn, 1000) */
interface Options {
    timeout: number;
    maxRetries: number | null;
    maxPoolSize: number | undefined;
}
const msg = "setTimeout(fn, 300) maxRetries: 3";
const tpl = `setInterval(fn, 1000)`;
const x = 3;
const opts = { timeout: undefined, maxRetries: null };
if (maxRetries === 3 || timeout >= 500) {
    doWork();
}
"""
    assert extract_scarcity_bounds("javascript", code) == []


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
def test_js_ts_interval_names_are_read_in_both_spellings_12580(stem):
    camel = f"{stem}Interval"
    upper = f"{stem.upper()}_INTERVAL"
    code = f"const {upper} = 30000;\nconst opts = {{ {camel}: 5000 }};\n"
    rows = [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("javascript", code)]
    assert rows == [
        ("interval", upper, 1),
        ("interval", camel, 2),
    ]


def test_js_ts_keepalive_and_ms_variants_12580():
    code = "const KEEP_ALIVE_INTERVAL = 30000;\nconst opts = { keepAliveInterval: 5000, pollIntervalMs: 250 };\n"
    rows = [(r["bound_kind"], r["construct"], r["line"]) for r in extract_scarcity_bounds("javascript", code)]
    assert rows == [
        ("interval", "KEEP_ALIVE_INTERVAL", 1),
        ("interval", "keepAliveInterval", 2),
        ("interval", "pollIntervalMs", 2),
    ]


@pytest.mark.parametrize(
    "code",
    [
        "const opts = { targetUpdateInterval: 10000 };\n",
        "const opts = { valCheckInterval: 1.0 };\n",
        "const TARGET_UPDATE_INTERVAL = 10000;\n",
        "const opts = { updateInterval: null };\n",
        "if (updateInterval === 5) doWork();\n",
        '// scanInterval = 30;\nconst s = "UPDATE_INTERVAL = 5";\n',
    ],
    ids=["step_count", "epoch_share", "upper_step_count", "null", "comparison", "comment_and_string"],
)
def test_js_ts_interval_lookalikes_are_not_periods_12580(code):
    assert extract_scarcity_bounds("javascript", code) == []


@pytest.mark.parametrize(
    "payload",
    [
        "setTimeout(() => {}, " + "1" * 20_000 + ")",
        "maxRetries: " + " " * 20_000 + "3",
        "setInterval(" + "(" * 5_000,
    ],
    ids=["long_digits", "long_spaces", "unclosed_parens"],
)
def test_js_ts_redos_linear_scaling(payload):
    t0 = time.process_time()
    extract_scarcity_bounds("javascript", payload)
    assert time.process_time() - t0 < 0.25
