---
description: "> **File Reference:** [gitgalaxy/tools/log_scanning/log_scanner.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/log_scanni..."
---
# Log Scanner (Streaming Telemetry & Dead Code Validator)

> **File Reference:** [gitgalaxy/tools/log_scanning/log_scanner.py](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/log_scanning/log_scanner.py)

## Engineering Summary
Static code analysis often flags legacy code as "dead" or unused, but removing it without runtime verification can cause production outages. Validating execution requires scanning large server or mainframe logs to find module invocation signatures. To accomplish this, the log scanner streams files line by line in binary mode in bounded memory, matching dynamic telemetry against statically generated program lists to check execution state. This subsystem is the GitGalaxy Log Scanner (`log-scanner`; deprecated alias: `terabyte-log-scanner`).

## Purpose
To provide single-pass log processing that cross-references static code analysis hypotheses against live execution logs, helping teams check whether suspected dead code actually executes.

## Problem Being Solved
Loading large log files into memory with standard string-processing tools causes high memory overhead. Security and ops teams need a way to check whether a piece of suspected dead code has zero execution hits in production logs over a timeframe without loading the entire file into RAM.

## Design
### Dual Target Discovery
The scanner accepts explicit keywords via CLI (`-k PROG01`) or ingests a GitGalaxy Intermediate Representation JSON file (`ir_state.json`), parsing `analysis.known_programs` to extract target module names dynamically.

### Binary Streaming & Performance
To process massive files without memory bottlenecks:
1. Compiles target keywords into binary byte patterns.
2. Streams the log file line-by-line in binary mode (`open(..., "rb")`).
3. Uses lazy line decoding: only matching lines are decoded into UTF-8 text and written to a filtered results log.

### Time-Series & Anomaly Filtering
Extracts chronological timestamps and groups hits into hourly buckets. It displays the top 15 highest-volume spikes and flags volume anomalies where hits exceed $3\times$ the interval average.

### Telemetry Sidecar
Exports a `dynamic_telemetry.json` sidecar containing execution counts for each monitored module. A count of zero confirms the dead code hypothesis, while $> 0$ validates active use.

## Pipeline Integration
Inputs received are raw server/mainframe log files and GitGalaxy IR state files (`ir_state.json`). Outputs produced are filtered text logs, terminal time-series histograms, and a telemetry sidecar (`dynamic_telemetry.json`). The sidecar feeds back into the GitGalaxy static analysis engine to close the loop on dead code reporting.

```mermaid
graph LR
    A[Log File] --> C[Binary Stream Reader]
    B[ir_state.json] --> C
    C --> D{Byte-Level Match?}
    D -- No --> E[Discard]
    D -- Yes --> F[Decode & Record Timestamp]
    F --> G[dynamic_telemetry.json]
    F --> H[Filtered Output Log]
```

## Tradeoffs
* **Binary Matching vs. Log Parsing:** By treating logs as raw byte streams and matching flat strings, the scanner achieves extreme performance but cannot execute complex semantic queries (e.g., joining events across different log formats) like a structured SIEM or Elasticsearch cluster.
* **Exact Keyword vs. Fuzzy Matching:** The tool relies on exact byte compilation of module names. It sacrifices fuzzy matching capabilities to maintain scanning velocity, meaning dynamic or heavily parameterized invocation strings may be missed.

## Limitations
* Execution counts represent log occurrences, which may overcount if a module logs multiple lines per invocation.
* Assumes timestamps follow standard ISO or syslog formats; bespoke time structures may fail parsing.

## Performance Notes
The scanner streams input one line at a time in binary mode and avoids UTF-8 decoding on non-matching lines, keeping memory usage bounded regardless of file size. Throughput depends on disk I/O, line length, and pattern count; no terabyte-scale benchmark has been recorded.

## Future Work
* **Current Behavior:** Outputs static JSON counters and terminal histograms.
* **Planned Improvements:** Support for streaming decompression of `.tar.gz` and `.zip` archives directly without requiring preliminary disk extraction.

## Related Components
* [GitGalaxy Platform](https://gitgalaxy.io/)
* [⬅️ Back to Master Index](index.md)

