---
description: "How to use cobolrt quirk telemetry and per-program exit-route reports to safely simplify translated Java away from the COBOL runtime."
---
# The cobolrt exit route

`cobolrt` reproduces IBM Enterprise COBOL semantics in Java so translated programs can be **proved** equivalent to the mainframe before anything is refactored. Unlike proprietary transpiler runtimes that lock you into byte-backed wrappers forever, `cobolrt` gives you an evidence-based **exit route** (`#4716`, epic `#4710`):

1. Turn on optional, low-overhead quirk telemetry in staging or production.
2. Collect a JSON snapshot of which COBOL quirk paths actually executed.
3. Generate a per-program simplification report showing which `cobolrt` calls can safely become plain Java (`long`, `BigDecimal`, `String`) — and which ones **must** stay in `cobolrt` because a COBOL quirk fired.
4. Apply the simplification, re-run the equivalence proof, and keep the suggested guard test.

## 1. Enabling telemetry

Telemetry is **off by default** (`RuleTelemetry.isEnabled() == false`). When off, every instrumentation site performs a single `volatile boolean` read and returns immediately with zero heap allocations.

### Zero-code JVM flags (recommended for staging / production)

Add two JVM system properties to your service startup:

```bash
java \
  -Dcobolrt.telemetry=true \
  -Dcobolrt.telemetry.dump=/var/log/cobolrt/cbpaup0c-telemetry.json \
  -jar your-modernized-service.jar
```

- `-Dcobolrt.telemetry=true` enables recording from startup.
- `-Dcobolrt.telemetry.dump=<path>` automatically enables recording and registers a lightweight JVM shutdown hook that writes `RuleTelemetry.toJson()` to `<path>` on exit.

### Programmatic API (for tests, batch jobs, or custom metrics endpoints)

```java
boolean previous = RuleTelemetry.swapEnabled(true);
try {
    // run workload
    String json = RuleTelemetry.toJson();       // {"RT-NUM-PACKED-SIGN":325,...}
    Map<String, Long> counts = RuleTelemetry.snapshot();
} finally {
    RuleTelemetry.swapEnabled(previous);
    RuleTelemetry.reset();
}
```

## 2. Measured overhead

Overhead is measured using per-thread CPU time (`ThreadMXBean.getCurrentThreadCpuTime()`), JIT warmup, and best-of-3 rounds via `tests/tools/cobolrt_bench.py`:

```bash
python tests/tools/cobolrt_bench.py --mode telemetry --iters 200000
```

Representative measurements (`200,000` iterations, best of 3 rounds, OpenJDK 17):

| Operation | Telemetry OFF | Telemetry ON | Delta | Relative |
|---|---:|---:|---:|---:|
| `packed_add_store` | 135.3 ns/op | 133.9 ns/op | -1.3 ns/op | -1.0% (within noise) |
| `zoned_ebcdic_add_store` | 202.8 ns/op | 221.1 ns/op | +18.3 ns/op | +9.0% |
| `binary_add_store` | 127.3 ns/op | 157.5 ns/op | +30.1 ns/op | +23.7% |
| `compare_alnum` | 44.0 ns/op | 55.3 ns/op | +11.4 ns/op | +25.8% |

In absolute terms, enabling telemetry adds **~11–30 nanoseconds per runtime operation** (`ConcurrentHashMap.get` + `LongAdder.increment`), which is negligible compared to database, IMS, VSAM, or CICS I/O. When disabled (the default), hot-path overhead is a single volatile boolean check.

## 3. Tracked COBOL quirks

Each telemetry counter is keyed by its rule ID in `docs/language_status/cobolrt_rules.json`:

| Rule ID | Quirk detected | Plain-Java replacement (when 0 hits) | Guard test to keep |
|---|---|---|---|
| `RT-NUM-TRUNC-BINARY` | High-order digit truncation (`TRUNC(STD)`) or binary width wrap (`TRUNC(BIN)` / `COMP-5`) | Plain `long` / `BigDecimal` assignment | Assert numeric values stay within `PICTURE` digit limits |
| `RT-NUM-NONDIGIT-GET-SIGN` | Non-digit byte in a zoned field during sign/value read | Plain `long` / `BigDecimal` without `Zoned` sign repair | Validate incoming records contain only digits at boundary ingest |
| `RT-NUM-NONDIGIT-ARITHMETIC` | Non-digit byte used in zoned arithmetic | Plain `BigDecimal` / `long` arithmetic | Keep boundary digit-validation test on arithmetic inputs |
| `RT-NUM-NONDIGIT-COMPARE` | Non-digit byte in zoned comparison | `BigDecimal.compareTo` / `Long.compare` | Keep boundary digit-validation test on compared fields |
| `RT-CBL-DIVIDE-INTERMEDIATE` | Every non-zero `DIVIDE`: the quotient's COBOL intermediate scale, truncated | `BigDecimal.divide` at the receiver's scale and rounding | Assert stored quotients match the COBOL truncation |
| `RT-CBL-MOVE-NONDIGIT` | Non-digit characters moved from a zoned sender (a same-shape byte copy included) | Typed Java field / DTO assignment | Verify no spaces or letters are moved into numeric receivers |
| `RT-NUM-ZONED-OVERPUNCH` | EBCDIC/ASCII overpunched sign (`{A-I` / `}J-R`) decoded or written | Standard signed decimal parsing (`BigDecimal`) | Assert external inputs use standard `+/-` or unsigned digits |
| `RT-CBL-ZERO-DIVISOR-NAN` | Division by zero returning COBOL NaN sentinel | `BigDecimal.divide` with explicit zero check | Assert divisors are non-zero (or handled by `ON SIZE ERROR`) |
| `RT-CBL-OSVS-INTERMEDIATE-ALIGN` | OS/VS intermediate decimal alignment truncation | Standard `BigDecimal` expression evaluation | Verify intermediate scales do not depend on OS/VS alignment |
| `RT-CBL-COMPARE-FIGURATIVE` | `LOW-VALUES` (`0x00`) or `HIGH-VALUES` (`0xFF`) compared | `String.equals` / `String.compareTo` | Assert compared fields never contain `0x00` or `0xFF` bytes |

## 4. Generating a per-program report

Join the collected telemetry JSON with the rule catalogue and your translated `*Service.java` file using `tests/tools/cobolrt_exit_report.py`:

```bash
# Markdown report (human-readable)
python tests/tools/cobolrt_exit_report.py telemetry.json \
  --source path/to/Cbpaup0cService.java \
  --program CBPAUP0C \
  --format md

# JSON report (machine-readable, schema cobolrt-exit-route/1)
python tests/tools/cobolrt_exit_report.py telemetry.json \
  --source path/to/Cbpaup0cService.java \
  --program CBPAUP0C \
  --format json \
  --output cbpaup0c-exit-report.json
```

### Report format (`cobolrt-exit-route/1`)

```json
{
  "format": "cobolrt-exit-route/1",
  "evidence": {
    "summary": "uses 4 rules; 2 DIFFERS, 2 MATCHED; ...",
    "total_rules_exercised": 4,
    "by_status": {"MATCHED": 2, "DIFFERS": 2},
    "by_calibration": {"uncalibrated": 4},
    "rules": [{"id": "RT-NUM-PACKED-SIGN", "hits": 325, "status": "MATCHED", "...": "..."}]
  },
  "exit_route": {
    "safe_to_simplify": [{"id": "RT-NUM-TRUNC-BINARY", "hits": 0, "simplification": "...", "guard": "..."}],
    "keep_runtime": [{"id": "RT-CBL-COMPARE-FIGURATIVE", "hits": 2, "title": "..."}]
  },
  "program": {
    "name": "CBPAUP0C",
    "source": "path/to/Cbpaup0cService.java",
    "total_sites": 39,
    "safe_sites": 28,
    "keep_sites": 11,
    "suggestions": [
      {
        "file": "path/to/Cbpaup0cService.java",
        "line": 474,
        "method": "p7",
        "category": "numeric_store_or_arith",
        "call": "f5_WS_AUTH_DATE = Cobol.zoned(v7, 5, 0, false, false, CS);",
        "governing_rules": ["RT-NUM-TRUNC-BINARY", "RT-NUM-NONDIGIT-ARITHMETIC", "RT-NUM-NONDIGIT-GET-SIGN"],
        "replacement": "Plain Java long / BigDecimal arithmetic and direct field assignment.",
        "evidence": {
          "rule_counts": {"RT-NUM-TRUNC-BINARY": 0, "RT-NUM-NONDIGIT-ARITHMETIC": 0, "RT-NUM-NONDIGIT-GET-SIGN": 0},
          "total_telemetry_hits": 1571,
          "summary": "0 quirk hits across RT-NUM-TRUNC-BINARY, RT-NUM-NONDIGIT-ARITHMETIC, RT-NUM-NONDIGIT-GET-SIGN (1571 total telemetry hits)"
        },
        "test_to_keep": "Assert numeric operands are valid digits and results fit within the COBOL PICTURE digit limit.",
        "status": "safe_to_simplify"
      }
    ],
    "kept": [
      {
        "line": 368,
        "method": "p1",
        "category": "figurative_compare",
        "status": "keep_runtime",
        "evidence": {"summary": "fired: RT-CBL-COMPARE-FIGURATIVE=2"}
      }
    ]
  }
}
```

### Over every det case (#10821)

```bash
GITGALAXY_TELEMETRY_SITES=1 python tests/tools/proof_sweep.py --det-only --no-ratchet --work WORK
python tests/tools/cobolrt_exit_report.py --sweep WORK
```

Each case counts the calls in its own program's service (called programs are left out). Over the 315 proven det cases
on 2026-12-12, 32,107 calls:

| | judged by program-wide hits | judged per call site |
|---|---|---|
| safe to simplify | 68.6% | **91.9%** |
| keep `cobolrt` | 31.4% | 2.2% |
| unobserved | none | 5.8% |

Rules the runtime counts but no call may be kept by are listed, with why, in `TELEMETRY_ONLY` in the report tool.
Most catalogue rules record no hit, so a call is judged only by the rules that do.

---

## 5. Simplification workflow

1. **Collect representative traffic:** Run with `-Dcobolrt.telemetry.dump=...` across a full business cycle (batch window, end-of-month, or staging replay) so rare data edge cases have a chance to fire.
2. **Generate the report:** Run `cobolrt_exit_report.py` per program.
3. **Only simplify `safe_to_simplify` sites:** Never remove `cobolrt` calls whose governing quirk rule fired (`keep_runtime`).
4. **Re-prove after every edit:** Run `tests/tools/equivalence.py run <case> --port <dir>` to verify the simplified Java still matches the COBOL oracle across every scenario and fault run.
5. **Keep the guard test:** Add the report's `test_to_keep` assertion at the program's input boundary so future upstream data changes fail loudly instead of silently diverging.

## 6. Worked example

See [docs/benchmarks/exit-route-cbpaup0c/README.md](benchmarks/exit-route-cbpaup0c/README.md) for a complete worked example on CardDemo's `CBPAUP0C` — showing live telemetry (`RT-CBL-COMPARE-FIGURATIVE=2` kept, 0-hit numeric calls simplified), a 24% reduction in `Cobol.*` calls (`96 -> 73`), and a full 14-run `PROVED` equivalence verdict.
