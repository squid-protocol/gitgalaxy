"""#12194 (owner rulings, 2026-12-27): only a call that records is a telemetry site.

Logger setup and annotations, `openlog`, `[LoggerMessage]` and metric-instrument creation record nothing; recording to an
instrument does. One table for csharp, scala, groovy, yacc, php and swift: the keyword-depth cases cover the core languages only.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "csharp": "class A {\n  void F() {\n    %s\n  }\n}\n",
    "scala": "object A {\n  def f(): Unit = {\n    %s\n  }\n}\n",
    "groovy": "def f() {\n  %s\n}\n",
    "yacc": "%%%%\nrule: TOKEN { %s } ;\n%%%%\n",
    "php": "<?php\nfunction f() {\n  %s\n}\n",
    "swift": "func f() throws {\n  %s\n}\n",
}
CASES = [
    (
        "csharp",
        '[LoggerMessage(Level = LogLevel.Warning, Message = "Stock low for {Sku}")]\npartial void StockLow(string sku);',
        0,
    ),
    ("csharp", "var scoped = Log.ForContext<OrderService>();", 0),
    ("csharp", 'var placed = meter.CreateCounter<long>("orders.placed");', 0),
    ("csharp", 'Log.ForContext("OrderId", id)\n    .ForContext<OrderService>()\n    .Warning("Order held");', 1),
    ("csharp", 'log.Information("Order {OrderId} placed", id);', 1),
    ("scala", "@Slf4j\nclass PaymentService", 0),
    ("scala", 'logger.warn("retry limit reached")', 1),
    ("groovy", "@Slf4j\nclass PaymentService {}", 0),
    ("groovy", "@Log\nclass AuditService {}", 0),
    ("groovy", "@Log4j2\nclass BillingService {}", 0),
    ("groovy", 'log.info("payment captured ${orderId}")', 1),
    ("yacc", 'openlog("parser", LOG_PID, LOG_USER);', 0),
    ("yacc", 'syslog(LOG_ERR, "parse error at line %d", line);', 1),
    ("php", "openlog('billing', LOG_PID, LOG_USER);", 0),
    ("php", "syslog(LOG_WARNING, 'queue is backing up');", 1),
    ("swift", 'let requests = Counter(label: "http_requests_total")', 0),
    ("swift", 'let sizes = Recorder(label: "payload_bytes", dimensions: [("route", route)])', 0),
    ("swift", 'let syncLog = Logger(subsystem: "com.acme.app", category: "sync")', 0),
    ("swift", 'Recorder(label: "payload_bytes", dimensions: [("route", route)])\n    .record(data.count)', 1),
    ("swift", "requestCounter.increment()", 1),
    ("swift", "latencyTimer.recordNanoseconds(elapsed)", 1),
    ("swift", "queueGauge.record(depth)", 1),
    ("swift", "connectionMeter.set(open)", 1),
    ("swift", "audioRecorder.record()", 0),
    ("swift", "queryParameter.set(value)", 0),
]


@pytest.mark.parametrize(("lang", "code", "sites"), CASES, ids=[f"{lang}-{code}" for lang, code, _ in CASES])
def test_only_a_recording_call_is_a_site(lang: str, code: str, sites: int) -> None:
    assert run_snippet(lang, "telemetry", WRAP[lang] % code) == sites
