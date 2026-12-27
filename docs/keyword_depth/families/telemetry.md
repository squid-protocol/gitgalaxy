<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `telemetry`

Child issue #12194 (epic #12170). Contract status `declared`; doc `docs/planted_family_contracts.md`.

> A call that records a log line, a metric or a trace through a logging or observability framework, as opposed to a bare print to standard output -- in the framework's own call form

Owner rulings:

- 2026-12-27 (#12170): telemetry takes up to two libraries per job (log, metric, trace), besides the standard and platform APIs. Standard/platform: Python logging and syslog; Java java.util.logging and System.Logger; Go log/slog, expvar and runtime/trace; C# ILogger and System.Diagnostics Activity, Metrics and EventSource; C syslog and sd_journal_*; Ruby Logger and Syslog; Swift os.Logger and os_signpost. Log: pino and winston (JavaScript), SLF4J and Log4j2 (Java, Kotlin), zap and logrus (Go), log and tracing (Rust), Serilog (C#), glog and spdlog (C++), PSR-3 LoggerInterface and Monolog (PHP), swift-log. Metric: prometheus_client (Python), prom-client (JavaScript), Micrometer (Java, Kotlin), the Prometheus client (Go), metrics (Rust), prometheus-client (Ruby), swift-metrics. Trace: OpenTelemetry in every language that has it.
- 2026-12-27 (#12170): sd_journal_send is a site, as syslog is (an operating-system logging API). GLib g_log_structured and Ruby StatsD.increment are not: neither library is dominant in its language.
- 2026-12-27 (#12170): ActiveSupport::Notifications.instrument is not a telemetry site: it is in-process publish/subscribe, an events site.

Group taxonomy: fixed 2026-12-27 by churn worker for #12194 (edge-case owner rulings still open).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 18/53 (33%) | - | 12283 |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 7 | 0 | 3 | 4 | 1 |
| clist | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 7 | 0 | 3 | 4 | 0 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 11 | 0 | 7 | 4 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V3 | 12 | 0 | 8 | 4 | 0 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 9 | 0 | 5 | 4 | 0 |
| javascript | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| jcl | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 8 | 0 | 4 | 4 | 0 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 7 | 0 | 3 | 4 | 0 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 11 | 0 | 7 | 4 | 0 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 8 | 0 | 4 | 4 | 2 |
| rust | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 9 | 0 | 5 | 4 | 0 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| declaration | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| file | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| import | . | . | . | . | . | 1 | . | . | 1 | 1 | 1 | . |
| log | . | . | 3 | 5 | 4 | 1 | . | . | 5 | . | 1 | . |
| logging | 2 | 2 | . | . | . | . | 3 | 1 | . | 1 | . | 3 |
| metric | . | . | 2 | 2 | 1 | 1 | . | . | 1 | . | 1 | . |
| metrics | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| print | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| string | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 |
| syslog | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | . |
| trace | . | . | 2 | 1 | . | . | . | . | 1 | . | . | . |
| tracing | . | . | . | . | . | . | . | 1 | . | 1 | . | 1 |
| writer | . | . | 1 | 1 | 1 | . | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-telemetry-first-01` | first | syslog | POSIX syslog call | counted |
| `c-telemetry-first-02` | first | logging | systemd sd_journal_send log | counted |
| `c-telemetry-first-03` | first | logging | GLib g_log_structured call | missed |
| `c-telemetry-first-04` | first | print | printf with log tag | left alone |
| `c-telemetry-first-05` | first | file | fprintf to log file | left alone |
| `c-telemetry-first-06` | first | declaration | logger pointer assignment | left alone |
| `c-telemetry-first-07` | first | string | log level string literal | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-telemetry-first-01` | first | syslog | POSIX syslog call | counted |
| `cpp-telemetry-first-02` | first | logging | spdlog error call | counted |
| `cpp-telemetry-first-03` | first | logging | glog LOG macro | counted |
| `cpp-telemetry-first-04` | first | print | std::cout with log tag | left alone |
| `cpp-telemetry-first-05` | first | file | ofstream log text write | left alone |
| `cpp-telemetry-first-06` | first | declaration | logger pointer declaration | left alone |
| `cpp-telemetry-first-07` | first | string | log level string assignment | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-telemetry-first-01` | first | metric | Metrics Counter.Add call | counted |
| `csharp-telemetry-first-02` | first | metric | Metrics Histogram.Record call | counted |
| `csharp-telemetry-first-03` | first | trace | ActivitySource.StartActivity span | counted |
| `csharp-telemetry-first-04` | first | trace | Activity.AddEvent trace event | counted |
| `csharp-telemetry-first-05` | first | log | EventSource.Write ETW event | counted |
| `csharp-telemetry-first-06` | first | log | ILogger LogWarning structured call | counted |
| `csharp-telemetry-first-07` | first | log | Serilog Log.Error call | counted |
| `csharp-telemetry-first-08` | first | print | Console.WriteLine stdout print | left alone |
| `csharp-telemetry-first-09` | first | declaration | ILogger creation without logging | left alone |
| `csharp-telemetry-first-10` | first | writer | StreamWriter file write | left alone |
| `csharp-telemetry-first-11` | first | string | log level string variable | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-telemetry-first-01` | first | log | log.Printf standard log call | counted |
| `go-telemetry-first-02` | first | log | log.Logger instance Println call | counted |
| `go-telemetry-first-03` | first | log | slog.Info structured log call | counted |
| `go-telemetry-first-04` | first | log | slog.ErrorContext contextual log | counted |
| `go-telemetry-first-05` | first | trace | runtime/trace.Log trace event | counted |
| `go-telemetry-first-06` | first | metric | expvar.Int counter Add | counted |
| `go-telemetry-first-07` | first | log | zap structured logger Error | counted |
| `go-telemetry-first-08` | first | metric | Prometheus CounterVec Inc | counted |
| `go-telemetry-first-09` | first | print | fmt.Println stdout print | left alone |
| `go-telemetry-first-10` | first | declaration | slog.Default assignment | left alone |
| `go-telemetry-first-11` | first | writer | fmt.Fprintln to file writer | left alone |
| `go-telemetry-first-12` | first | string | log level string variable | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-telemetry-first-01` | first | log | java.util.logging chained warning | counted |
| `java-telemetry-first-02` | first | log | java.util.logging leveled log | counted |
| `java-telemetry-first-03` | first | log | System.Logger log call | counted |
| `java-telemetry-first-04` | first | log | SLF4J parameterized warn call | counted |
| `java-telemetry-first-05` | first | metric | Micrometer counter increment | counted |
| `java-telemetry-first-06` | first | print | System.out.println stdout print | left alone |
| `java-telemetry-first-07` | first | declaration | SLF4J logger lookup | left alone |
| `java-telemetry-first-08` | first | writer | BufferedWriter file write | left alone |
| `java-telemetry-first-09` | first | string | log level string variable | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-telemetry-first-01` | first | log | structured logger error call | counted |
| `javascript-telemetry-first-02` | first | metric | Prometheus counter increment | counted |
| `javascript-telemetry-first-03` | first | print | console.log stdout print | left alone |
| `javascript-telemetry-first-04` | first | declaration | logger creation without logging | left alone |
| `javascript-telemetry-first-05` | first | import | CommonJS logging package require | left alone |
| `javascript-telemetry-first-06` | first | string | log level string constant | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-telemetry-first-01` | first | logging | java.util.logging log call | counted |
| `kotlin-telemetry-first-02` | first | logging | System.Logger log call | counted |
| `kotlin-telemetry-first-03` | first | logging | kotlin-logging lambda log | counted |
| `kotlin-telemetry-first-04` | first | metrics | Micrometer counter increment | counted |
| `kotlin-telemetry-first-05` | first | print | println with log tag | left alone |
| `kotlin-telemetry-first-06` | first | file | Writer write log text | left alone |
| `kotlin-telemetry-first-07` | first | declaration | logger variable declaration | left alone |
| `kotlin-telemetry-first-08` | first | string | log level string literal | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-telemetry-first-01` | first | syslog | syslog call | counted |
| `php-telemetry-first-02` | first | logging | PSR-3 logger error call | counted |
| `php-telemetry-first-03` | first | tracing | OpenTelemetry startSpan call | counted |
| `php-telemetry-first-04` | first | print | echo with log tag | left alone |
| `php-telemetry-first-05` | first | file | fwrite to log file | left alone |
| `php-telemetry-first-06` | first | declaration | logger variable assignment | left alone |
| `php-telemetry-first-07` | first | string | log level string literal | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-telemetry-first-01` | first | log | logging module warning call | counted |
| `python-telemetry-first-02` | first | log | Logger instance error call | counted |
| `python-telemetry-first-03` | first | log | Logger exception traceback call | counted |
| `python-telemetry-first-04` | first | log | logging dynamic level call | counted |
| `python-telemetry-first-05` | first | log | syslog daemon log call | counted |
| `python-telemetry-first-06` | first | metric | Prometheus counter increment | counted |
| `python-telemetry-first-07` | first | trace | OpenTelemetry trace span | counted |
| `python-telemetry-first-08` | first | print | bare print to stdout | left alone |
| `python-telemetry-first-09` | first | declaration | logger lookup without logging | left alone |
| `python-telemetry-first-10` | first | import | logging module import | left alone |
| `python-telemetry-first-11` | first | string | log level string literal | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-telemetry-first-01` | first | logging | Logger warn call | counted |
| `ruby-telemetry-first-02` | first | syslog | Syslog.err call | counted |
| `ruby-telemetry-first-03` | first | tracing | ActiveSupport Notifications instrument | missed |
| `ruby-telemetry-first-04` | first | metrics | StatsD increment metric | missed |
| `ruby-telemetry-first-05` | first | print | puts with log tag | left alone |
| `ruby-telemetry-first-06` | first | file | File puts write | left alone |
| `ruby-telemetry-first-07` | first | import | require logger package | left alone |
| `ruby-telemetry-first-08` | first | declaration | logger variable assignment | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-telemetry-first-01` | first | log | tracing::info! structured event | counted |
| `rust-telemetry-first-02` | first | metric | metrics::counter! increment | counted |
| `rust-telemetry-first-03` | first | print | println! stdout macro | left alone |
| `rust-telemetry-first-04` | first | import | log crate use import | left alone |
| `rust-telemetry-first-05` | first | declaration | logger struct declaration | left alone |
| `rust-telemetry-first-06` | first | string | log level string literal | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-telemetry-first-01` | first | logging | os.Logger warning call | counted |
| `swift-telemetry-first-02` | first | logging | os_log unified logging call | counted |
| `swift-telemetry-first-03` | first | tracing | os_signpost trace event | counted |
| `swift-telemetry-first-04` | first | logging | swift-log structured error | counted |
| `swift-telemetry-first-05` | first | metrics | swift-metrics Counter increment | counted |
| `swift-telemetry-first-06` | first | print | print with log tag | left alone |
| `swift-telemetry-first-07` | first | file | FileHandle write log line | left alone |
| `swift-telemetry-first-08` | first | declaration | logger optional declaration | left alone |
| `swift-telemetry-first-09` | first | string | log level string literal | left alone |

