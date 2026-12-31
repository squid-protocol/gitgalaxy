<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `telemetry`

Child issue #12194 (epic #12170). Contract status `declared`; doc `docs/planted_family_contracts.md`.

> A call that records a log line, a metric or a trace through a logging or observability framework, as opposed to a bare print to standard output -- in the framework's own call form

Owner rulings:

- 2026-12-27 (#12170): telemetry takes up to two libraries per job (log, metric, trace), besides the standard and platform APIs. Standard/platform: Python logging and syslog; Java java.util.logging and System.Logger; Go log/slog, expvar and runtime/trace; C# ILogger and System.Diagnostics Activity, Metrics and EventSource; C syslog and sd_journal_*; Ruby Logger and Syslog; Swift os.Logger and os_signpost. Log: pino and winston (JavaScript), SLF4J and Log4j2 (Java, Kotlin), zap and logrus (Go), log and tracing (Rust), Serilog (C#), glog and spdlog (C++), PSR-3 LoggerInterface and Monolog (PHP), swift-log. Metric: prometheus_client (Python), prom-client (JavaScript), Micrometer (Java, Kotlin), the Prometheus client (Go), metrics (Rust), prometheus-client (Ruby), swift-metrics. Trace: OpenTelemetry in every language that has it.
- 2026-12-27 (#12170): sd_journal_send is a site, as syslog is (an operating-system logging API). GLib g_log_structured and Ruby StatsD.increment are not: neither library is dominant in its language.
- 2026-12-27 (#12170): ActiveSupport::Notifications.instrument is not a telemetry site: it is in-process publish/subscribe, an events site.
- 2026-12-27 (#12194): only a call that records is a site. Logger setup and logger annotations (getLogger, openlog, @Slf4j, [LoggerMessage]) are not; creating a metric instrument is not, recording to it is; an 'is debug on?' check (isDebugEnabled, log_enabled!) is not; a standard-library log writer (go log.Printf) is.

Group taxonomy: fixed 2026-12-27 by churn worker for #12194 (edge-case owner rulings still open).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 18/53 (33%) | - | 12283 |
| 2026-12-27 | hidden | gemini-4-neon-high | 46/53 (86%) | 20/53 (37%) | 12293 |
| 2026-12-28 | hidden | gemini-4-neon-high | 21/41 (51%) | 20/41 (48%) | 12396 |
| 2026-12-29 | hidden | claude-opus | 2/4 (50%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 161/181 (88%) | 71/181 (39%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 4/4 | 0/1 | 9 | 5 | 9 | 5 | 0 |
| ada | 3 | V3~ | - | - | 11 | 4 | 7 | 8 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 2/3 | 0/4 | 8 | 7 | 6 | 9 | 2 |
| clist | 2 | V4~ | 1/1 | 1/3 | 5 | 4 | 2 | 7 | 2 |
| cobol | 2 | V4~ | 3/3 | 0/4 | 14 | 12 | 11 | 15 | 1 |
| cpp | 1 | V4 | 3/3 | 0/4 | 8 | 7 | 6 | 9 | 0 |
| crystal | 3 | V4~ | 3/8 | 0/4 | 14 | 12 | 18 | 8 | 5 |
| csharp | 1 | V4 | 6/10 | 0/4 | 11 | 24 | 23 | 12 | 4 |
| dart | 3 | V4~ | 5/6 | 0/4 | 14 | 10 | 16 | 8 | 2 |
| db2_sql | 2 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| dockerfile | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| elixir | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| fortran | 3 | V3~ | - | - | 10 | 4 | 6 | 8 | 0 |
| fsharp | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| go | 1 | V4 | 6/7 | 0/4 | 20 | 11 | 20 | 11 | 0 |
| groovy | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| haskell | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| hlasm | 2 | V4~ | 4/5 | 0/3 | 12 | 8 | 13 | 7 | 4 |
| html | 3 | V4~ | 3/7 | 0/4 | 14 | 11 | 17 | 8 | 10 |
| java | 1 | V4 | 5/6 | 0/4 | 19 | 10 | 15 | 14 | 0 |
| javascript | 1 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| jcl | 2 | V4~ | - | - | 10 | 9 | 4 | 15 | 8 |
| julia | 3 | V4~ | 6/7 | 0/4 | 10 | 11 | 13 | 8 | 1 |
| kotlin | 1 | V4 | 4/4 | 0/4 | 12 | 8 | 10 | 10 | 0 |
| livecode | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| lua | 3 | V4~ | 5/7 | 0/3 | 8 | 10 | 11 | 7 | 2 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| matlab | 3 | V3~ | - | - | 12 | 4 | 8 | 8 | 0 |
| nim | 3 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| objective-c | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| ocaml | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| perl | 3 | V4~ | 3/3 | 0/4 | 7 | 7 | 6 | 8 | 0 |
| php | 1 | V4 | 4/4 | 0/4 | 7 | 15 | 10 | 12 | 0 |
| pli | 2 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 1 |
| postgresql | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| powershell | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| python | 1 | V4 | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| r | 3 | V4~ | 6/10 | 0/2 | 9 | 12 | 15 | 6 | 4 |
| rexx | 2 | V4~ | 1/1 | 1/4 | 5 | 5 | 2 | 8 | 2 |
| ruby | 1 | V4 | 2/4 | 0/4 | 8 | 8 | 6 | 10 | 2 |
| rust | 1 | V4 | 2/2 | 0/4 | 15 | 6 | 8 | 13 | 0 |
| scala | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| scheme | 3 | V4~ | 7/7 | 0/4 | 10 | 11 | 13 | 8 | 0 |
| shell | 3 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| sqlite | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| swift | 1 | V4 | 8/8 | 0/4 | 9 | 22 | 19 | 12 | 0 |
| tcl | 3 | V4~ | 9/9 | 0/3 | 13 | 12 | 18 | 7 | 0 |
| typescript | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| yacc | 3 | V1 | 1/6 | 0/4 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| zig | 3 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| check | . | . | 1 | . | . | . | . | . | . | . | . | . |
| declaration | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 2 |
| event | . | . | . | . | . | . | . | . | . | . | . | 1 |
| file | 2 | 2 | 1 | 1 | 1 | 1 | 2 | 2 | . | 1 | 1 | 2 |
| import | . | . | . | . | . | 1 | . | . | 2 | 2 | 2 | . |
| level-check | . | . | . | 1 | 2 | . | . | . | . | . | 2 | . |
| log | 3 | 2 | 8 | 5 | 4 | 1 | 3 | 5 | 5 | 2 | 1 | 7 |
| logging | 2 | 2 | 3 | 6 | 4 | 1 | 3 | 1 | 5 | 1 | 1 | 3 |
| math | 1 | . | . | . | . | . | . | 1 | . | . | . | . |
| metric | . | . | 4 | 9 | 7 | 1 | 4 | . | 1 | 1 | 7 | 2 |
| metrics | . | . | 2 | . | 1 | . | 1 | . | 1 | 1 | . | 1 |
| print | 2 | 2 | 3 | 2 | 2 | 2 | 2 | 3 | 2 | 2 | 2 | 3 |
| setup | 1 | 1 | 2 | . | 2 | . | 1 | 2 | . | . | . | 2 |
| string | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 |
| syslog | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | . |
| trace | . | 1 | 5 | 1 | . | . | . | 2 | 1 | 1 | 1 | 5 |
| tracing | . | . | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 |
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
| `c-telemetry-holdout-01` | holdout | log | POSIX syslog call | counted |
| `c-telemetry-holdout-02` | holdout | log | systemd journal structured log | counted |
| `c-telemetry-holdout-03` | holdout | log | zlog category log | missed |
| `c-telemetry-holdout-04` | holdout | print | printf stdout print | left alone |
| `c-telemetry-holdout-05` | holdout | math | math natural logarithm | left alone |
| `c-telemetry-holdout-06` | holdout | string | string mentioning log level | left alone |
| `c-telemetry-holdout-07` | holdout | file | fprintf direct file write | left alone |
| `c-telemetry-first-08` | first | setup | openlog | left alone (ruled: owner 2026-12-27 (#12194)) |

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
| `cpp-telemetry-holdout-01` | holdout | log | POSIX syslog call | counted |
| `cpp-telemetry-holdout-02` | holdout | log | spdlog formatted log | counted |
| `cpp-telemetry-holdout-03` | holdout | trace | OpenTelemetry trace span | counted |
| `cpp-telemetry-holdout-04` | holdout | print | std::cout console print | left alone |
| `cpp-telemetry-holdout-05` | holdout | declaration | logger variable declaration | left alone |
| `cpp-telemetry-holdout-06` | holdout | string | string containing log level | left alone |
| `cpp-telemetry-holdout-07` | holdout | file | direct file stream write | left alone |
| `cpp-telemetry-first-08` | first | setup | openlog | left alone (ruled: owner 2026-12-27 (#12194)) |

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
| `csharp-telemetry-holdout-01` | holdout | metrics | Metrics Counter.Add call | counted |
| `csharp-telemetry-holdout-02` | holdout | metrics | Metrics Histogram.Record call | counted |
| `csharp-telemetry-holdout-03` | holdout | tracing | ActivitySource.StartActivity span | counted |
| `csharp-telemetry-holdout-04` | holdout | logging | EventLog.WriteEntry call | counted |
| `csharp-telemetry-holdout-05` | holdout | logging | ILogger.LogError structured log | counted |
| `csharp-telemetry-holdout-06` | holdout | logging | Serilog Log.Warning call | counted |
| `csharp-telemetry-holdout-07` | holdout | print | Console.WriteLine call | left alone |
| `csharp-telemetry-holdout-08` | holdout | declaration | logger variable assignment | left alone |
| `csharp-telemetry-holdout-09` | holdout | string | log level string literal | left alone |
| `csharp-telemetry-holdout-10` | holdout | file | StreamWriter.WriteLine call | left alone |
| `csharp-telemetry-holdout-11` | holdout | log | ILogger extension method | counted |
| `csharp-telemetry-holdout-12` | holdout | log | ILogger.Log with LogLevel | missed |
| `csharp-telemetry-holdout-13` | holdout | metric | Metrics Counter.Add | counted |
| `csharp-telemetry-holdout-14` | holdout | metric | Metrics Histogram.Record | counted |
| `csharp-telemetry-holdout-15` | holdout | trace | ActivitySource.StartActivity | counted |
| `csharp-telemetry-holdout-16` | holdout | trace | Activity.AddEvent | counted |
| `csharp-telemetry-holdout-17` | holdout | log | EventSource.WriteEvent | missed |
| `csharp-telemetry-holdout-18` | holdout | log | Trace.TraceWarning | missed |
| `csharp-telemetry-holdout-19` | holdout | log | Serilog static log | counted |
| `csharp-telemetry-holdout-20` | holdout | trace | OpenTelemetry StartActiveSpan | missed |
| `csharp-telemetry-holdout-21` | holdout | print | Console.Error.WriteLine | left alone |
| `csharp-telemetry-holdout-22` | holdout | check | ILogger.IsEnabled check | left alone |
| `csharp-telemetry-holdout-23` | holdout | setup | Meter.CreateCounter setup | left alone |
| `csharp-telemetry-holdout-24` | holdout | setup | ILoggerFactory.CreateLogger | left alone |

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
| `go-telemetry-holdout-01` | holdout | logging | log.Printf package call | counted |
| `go-telemetry-holdout-02` | holdout | logging | log.Fatalf fatal log call | counted |
| `go-telemetry-holdout-03` | holdout | logging | slog.Info structured log | counted |
| `go-telemetry-holdout-04` | holdout | logging | slog Logger ErrorContext call | counted |
| `go-telemetry-holdout-05` | holdout | logging | slog.LogAttrs typed log call | counted |
| `go-telemetry-holdout-06` | holdout | logging | zap structured logger call | counted |
| `go-telemetry-holdout-07` | holdout | tracing | OpenTelemetry tracer.Start span | counted |
| `go-telemetry-holdout-08` | holdout | print | fmt.Println call | left alone |
| `go-telemetry-holdout-09` | holdout | declaration | slog.Default assignment | left alone |
| `go-telemetry-holdout-10` | holdout | string | log level string literal | left alone |
| `go-telemetry-holdout-11` | holdout | file | fmt.Fprintln to file | left alone |
| `go-telemetry-first-13` | first | metric | expvar creation | left alone (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-14` | first | metric | prometheus child lookup | left alone (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-15` | first | level-check | slog Enabled | left alone (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-16` | first | metric | expvar create and add | counted (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-17` | first | metric | gauge set by labels | counted (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-18` | first | metric | set to current time | counted (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-19` | first | metric | labels over several lines | counted (ruled: owner 2026-12-27 (#12194)) |
| `go-telemetry-first-20` | first | metric | call after a trailing dot | counted (ruled: owner 2026-12-27 (#12194)) |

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
| `java-telemetry-holdout-01` | holdout | logging | JUL Logger.getLogger warning call | counted |
| `java-telemetry-holdout-02` | holdout | logging | JUL logger.log with Level | counted |
| `java-telemetry-holdout-03` | holdout | tracing | JUL logger.entering trace | counted |
| `java-telemetry-holdout-04` | holdout | logging | System.Logger log call | counted |
| `java-telemetry-holdout-05` | holdout | logging | SLF4J parameterized log call | counted |
| `java-telemetry-holdout-06` | holdout | metrics | Micrometer counter increment | counted |
| `java-telemetry-holdout-07` | holdout | print | System.out.println call | left alone |
| `java-telemetry-holdout-08` | holdout | declaration | Logger retrieval assignment | left alone |
| `java-telemetry-holdout-09` | holdout | string | log level string literal | left alone |
| `java-telemetry-holdout-10` | holdout | file | FileWriter write call | left alone |
| `java-telemetry-first-10` | first | setup | factory lookup | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-11` | first | setup | logger annotation | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-12` | first | metric | counter creation | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-13` | first | metric | builder registration | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-14` | first | level-check | is debug enabled | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-15` | first | level-check | jul isLoggable | left alone (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-16` | first | metric | create and record chain | counted (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-17` | first | metric | builder chain recorded | counted (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-18` | first | metric | held counter recorded | counted (ruled: owner 2026-12-27 (#12194)) |
| `java-telemetry-first-19` | first | metric | held timer recorded | counted (ruled: owner 2026-12-27 (#12194)) |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-telemetry-first-01` | first | log | structured logger error call | counted |
| `javascript-telemetry-first-02` | first | metric | Prometheus counter increment | counted |
| `javascript-telemetry-first-03` | first | print | console.log stdout print | left alone |
| `javascript-telemetry-first-04` | first | declaration | logger creation without logging | left alone |
| `javascript-telemetry-first-05` | first | import | CommonJS logging package require | left alone |
| `javascript-telemetry-first-06` | first | string | log level string constant | left alone |
| `javascript-telemetry-holdout-01` | holdout | logging | pino structured log call | counted |
| `javascript-telemetry-holdout-02` | holdout | tracing | OpenTelemetry startSpan call | counted |
| `javascript-telemetry-holdout-03` | holdout | print | console.log call | left alone |
| `javascript-telemetry-holdout-04` | holdout | declaration | logger variable assignment | left alone |
| `javascript-telemetry-holdout-05` | holdout | string | log level string literal | left alone |
| `javascript-telemetry-holdout-06` | holdout | file | write stream log line | left alone |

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
| `kotlin-telemetry-holdout-01` | holdout | log | java.util.logging Logger call | counted |
| `kotlin-telemetry-holdout-02` | holdout | log | System.Logger log call | counted |
| `kotlin-telemetry-holdout-03` | holdout | log | SLF4J logger call | counted |
| `kotlin-telemetry-holdout-04` | holdout | metric | Micrometer counter increment | counted |
| `kotlin-telemetry-holdout-05` | holdout | print | println stdout print | left alone |
| `kotlin-telemetry-holdout-06` | holdout | declaration | logger variable assignment | left alone |
| `kotlin-telemetry-holdout-07` | holdout | string | string mentioning log level | left alone |
| `kotlin-telemetry-holdout-08` | holdout | file | writer direct file write | left alone |
| `kotlin-telemetry-first-09` | first | setup | factory lookup | left alone (ruled: owner 2026-12-27 (#12194)) |
| `kotlin-telemetry-first-10` | first | metric | counter creation | left alone (ruled: owner 2026-12-27 (#12194)) |
| `kotlin-telemetry-first-11` | first | metric | held counter recorded | counted (ruled: owner 2026-12-27 (#12194)) |
| `kotlin-telemetry-first-12` | first | metric | trailing lambda record | counted (ruled: owner 2026-12-27 (#12194)) |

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
| `php-telemetry-holdout-01` | holdout | log | syslog system log | counted |
| `php-telemetry-holdout-02` | holdout | log | PSR-3 logger method call | counted |
| `php-telemetry-holdout-03` | holdout | trace | OpenTelemetry span start | counted |
| `php-telemetry-holdout-04` | holdout | print | echo stdout print | left alone |
| `php-telemetry-holdout-05` | holdout | declaration | logger variable assignment | left alone |
| `php-telemetry-holdout-06` | holdout | string | string mentioning log level | left alone |
| `php-telemetry-holdout-07` | holdout | file | fwrite direct file write | left alone |
| `php-telemetry-holdout-08` | holdout | log | PHP syslog | counted |
| `php-telemetry-holdout-09` | holdout | log | PHP error_log | counted |
| `php-telemetry-holdout-10` | holdout | log | PSR-3 LoggerInterface call | counted |
| `php-telemetry-holdout-11` | holdout | trace | OpenTelemetry startSpan | counted |
| `php-telemetry-holdout-12` | holdout | print | stderr fwrite | left alone |
| `php-telemetry-holdout-13` | holdout | setup | PHP openlog setup | left alone |
| `php-telemetry-holdout-14` | holdout | setup | Monolog Logger constructor | left alone |
| `php-telemetry-holdout-15` | holdout | math | PHP math log | left alone |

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
| `python-telemetry-holdout-01` | holdout | logging | logging module function call | counted |
| `python-telemetry-holdout-02` | holdout | logging | bound logger method call | counted |
| `python-telemetry-holdout-03` | holdout | logging | logger exception call | counted |
| `python-telemetry-holdout-04` | holdout | logging | dynamic-level logger.log call | counted |
| `python-telemetry-holdout-05` | holdout | logging | chained getLogger info call | counted |
| `python-telemetry-holdout-06` | holdout | tracing | OpenTelemetry trace span | counted |
| `python-telemetry-holdout-07` | holdout | metrics | Prometheus counter increment | counted |
| `python-telemetry-holdout-08` | holdout | print | bare print call | left alone |
| `python-telemetry-holdout-09` | holdout | declaration | logger retrieval assignment | left alone |
| `python-telemetry-holdout-10` | holdout | import | logging package import | left alone |
| `python-telemetry-holdout-11` | holdout | string | log level string literal | left alone |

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
| `ruby-telemetry-holdout-01` | holdout | log | stdlib Logger block call | counted |
| `ruby-telemetry-holdout-02` | holdout | log | stdlib Syslog call | counted |
| `ruby-telemetry-holdout-03` | holdout | trace | ActiveSupport::Notifications instrument | left alone (ruled: owner ruling 2026-12-27 (#12170): ActiveSupport::Notifications.instrument is in-process pub/sub, an `events` site, not telemetry) |
| `ruby-telemetry-holdout-04` | holdout | metric | StatsD counter increment | left alone (ruled: owner ruling 2026-12-27 (#12170): StatsD is not the dominant Ruby metrics library, so it is not a telemetry site) |
| `ruby-telemetry-holdout-05` | holdout | print | puts console print | left alone |
| `ruby-telemetry-holdout-06` | holdout | declaration | logger variable assignment | left alone |
| `ruby-telemetry-holdout-07` | holdout | import | require logger package | left alone |
| `ruby-telemetry-holdout-08` | holdout | string | string mentioning log level | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-telemetry-first-01` | first | log | tracing::info! structured event | counted |
| `rust-telemetry-first-02` | first | metric | metrics::counter! increment | counted |
| `rust-telemetry-first-03` | first | print | println! stdout macro | left alone |
| `rust-telemetry-first-04` | first | import | log crate use import | left alone |
| `rust-telemetry-first-05` | first | declaration | logger struct declaration | left alone |
| `rust-telemetry-first-06` | first | string | log level string literal | left alone |
| `rust-telemetry-holdout-01` | holdout | logging | log crate warn! macro | counted |
| `rust-telemetry-holdout-02` | holdout | tracing | tracing crate info! event | counted |
| `rust-telemetry-holdout-03` | holdout | print | println! macro call | left alone |
| `rust-telemetry-holdout-04` | holdout | import | use log macro import | left alone |
| `rust-telemetry-holdout-05` | holdout | string | log level string literal | left alone |
| `rust-telemetry-holdout-06` | holdout | file | writeln! to file writer | left alone |
| `rust-telemetry-first-07` | first | metric | macro creates handle | left alone (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-08` | first | metric | describe macro | left alone (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-09` | first | metric | meter lookup | left alone (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-10` | first | level-check | log_enabled | left alone (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-11` | first | level-check | tracing enabled | left alone (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-12` | first | metric | chained set | counted (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-13` | first | metric | old value form | counted (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-14` | first | metric | held counter recorded | counted (ruled: owner 2026-12-27 (#12194)) |
| `rust-telemetry-first-15` | first | trace | tracer starts span | counted (ruled: owner 2026-12-27 (#12194)) |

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
| `swift-telemetry-holdout-01` | holdout | log | os.Logger unified log | counted |
| `swift-telemetry-holdout-02` | holdout | log | os_log function call | counted |
| `swift-telemetry-holdout-03` | holdout | trace | os_signpost trace marker | counted |
| `swift-telemetry-holdout-04` | holdout | trace | OSSignposter beginInterval | counted |
| `swift-telemetry-holdout-05` | holdout | log | swift-log structured metadata log | counted |
| `swift-telemetry-holdout-06` | holdout | metric | swift-metrics Counter increment | counted |
| `swift-telemetry-holdout-07` | holdout | print | print console output | left alone |
| `swift-telemetry-holdout-08` | holdout | declaration | Logger initialization only | left alone |
| `swift-telemetry-holdout-09` | holdout | string | string mentioning log level | left alone |
| `swift-telemetry-holdout-10` | holdout | file | FileHandle direct write | left alone |
| `swift-telemetry-holdout-11` | holdout | log | os.Logger level method | counted |
| `swift-telemetry-holdout-12` | holdout | log | os.Logger.log with level | counted |
| `swift-telemetry-holdout-13` | holdout | log | os_log function | counted |
| `swift-telemetry-holdout-14` | holdout | trace | os_signpost function | counted |
| `swift-telemetry-holdout-15` | holdout | trace | OSSignposter.beginInterval | counted |
| `swift-telemetry-holdout-16` | holdout | trace | OSSignposter.emitEvent | counted |
| `swift-telemetry-holdout-17` | holdout | log | swift-log metadata log | counted |
| `swift-telemetry-holdout-18` | holdout | metric | swift-metrics Timer.recordNanoseconds | counted |
| `swift-telemetry-holdout-19` | holdout | print | Swift print | left alone |
| `swift-telemetry-holdout-20` | holdout | setup | os.Logger initializer | left alone |
| `swift-telemetry-holdout-21` | holdout | setup | swift-metrics Counter init | left alone |
| `swift-telemetry-holdout-22` | holdout | event | NotificationCenter.post | left alone |


731 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/telemetry.json`.
