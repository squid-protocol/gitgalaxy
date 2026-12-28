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


# The hidden set's scala, groovy and yacc cases (2026-12-28, rules frozen at 34ad2d95ed; writer gemini-4-neon-high).
# `sites` is 1 for a plant (one or more hits is a find) and 0 for a lookalike.
OPEN = pytest.mark.xfail(strict=True, reason="#12194: open line on the telemetry depth checklist")
HIDDEN = [
    pytest.param("scala", 'if (misses > 3) julLogger.warning(s"Cache miss for key $cacheKey")', 1, marks=OPEN),
    pytest.param("scala", 'julLogger.log(Level.SEVERE, s"Failed to persist order $orderId", err)', 1, marks=OPEN),
    pytest.param("scala", 'julLogger.log(new LogRecord(Level.INFO, s"Dispatched batch $batchId"))', 1, marks=OPEN),
    pytest.param(
        "scala",
        'sysLogger.log(System.Logger.Level.INFO, "Worker {0} ready on port {1}", workerId, port)',
        1,
        marks=OPEN,
    ),
    ("scala", 'logger.error(s"Failed to charge order $orderId", ex)', 1),
    pytest.param("scala", 'val span = tracer.spanBuilder("inventory.reserve").startSpan()', 1, marks=OPEN),
    ("scala", 'Console.err.println(s"[ERROR] Order $orderId failed validation")', 0),
    ("scala", "val logger = LoggerFactory.getLogger(getClass)", 0),
    ("scala", "if (logger.isDebugEnabled) payload = renderPayload(req)", 0),
    ("scala", "val score = scala.math.log(1.0 + termFrequency)", 0),
    pytest.param("groovy", 'julLogger.warning("Slow response from ${endpoint} (${elapsedMs}ms)")', 1, marks=OPEN),
    pytest.param("groovy", 'julLogger.fine { "Computed ${items.size()} line items for ${cartId}" }', 1, marks=OPEN),
    pytest.param("groovy", 'julLogger.log(Level.SEVERE, "Failed to sync tenant ${tenantId}", ex)', 1, marks=OPEN),
    pytest.param("groovy", 'julLogger.log(new LogRecord(Level.INFO, "Completed job ${jobId}"))', 1, marks=OPEN),
    pytest.param(
        "groovy",
        "sysLogger.log(System.Logger.Level.WARNING, 'Fallback mirror selected for {0}', artifact)",
        1,
        marks=OPEN,
    ),
    ("groovy", "if (attempt > 1) {\n    logger.error('Failed to charge invoice {}', invoiceId, ex)\n}", 1),
    pytest.param("groovy", "def span = tracer.spanBuilder('billing.invoice').startSpan()", 1, marks=OPEN),
    ("groovy", 'println "[WARN] Retrying connection to ${host}"', 0),
    ("groovy", "def logger = Logger.getLogger('InventoryService')", 0),
    ("groovy", "if (logger.isDebugEnabled()) {\n    summary = items.join(', ')\n}", 0),
    ("groovy", "new File('/var/tmp/audit.log') << \"user=${userId} action=login\\n\"", 0),
    ("yacc", 'syslog(LOG_ERR, "unexpected token %s at line %d", yytext, yylineno);', 1),
    pytest.param("yacc", "vsyslog(LOG_WARNING, fmt, ap);", 1, marks=OPEN),
    pytest.param(
        "yacc",
        'if (strict_mode)\n    sd_journal_print(LOG_WARNING, "deprecated option %s", option_name);',
        1,
        marks=OPEN,
    ),
    pytest.param(
        "yacc",
        'sd_journal_send("MESSAGE=invalid directive %s", directive, "PRIORITY=%i", LOG_ERR, NULL);',
        1,
        marks=OPEN,
    ),
    pytest.param("yacc", "sd_journal_sendv(iov, iov_count);", 1, marks=OPEN),
    pytest.param("yacc", 'sd_journal_perror("parser buffer resize failed");', 1, marks=OPEN),
    ("yacc", 'fprintf(stderr, "[ERROR] syntax error near %s on line %d\\n", yytext, yylineno);', 0),
    ("yacc", 'openlog("cfgparser", LOG_PID | LOG_NDELAY, LOG_DAEMON);', 0),
    ("yacc", "setlogmask(LOG_UPTO(LOG_WARNING));", 0),
    ("yacc", "double val = log(operand);", 0),
]


@pytest.mark.parametrize(("lang", "code", "sites"), HIDDEN)
def test_hidden_set(lang: str, code: str, sites: int) -> None:
    assert (run_snippet(lang, "telemetry", WRAP[lang] % code) > 0) == bool(sites)
