---
description: "CPU-time benchmarks, batch-volume throughput, and A/B parity proofs for cobolrt fast paths (#4717)."
---
# cobolrt performance & proven fast paths

Mainframe batch jobs process millions of records per window. A common concern with exact COBOL-in-Java runtimes is that byte-accurate `COMP-3`, `DISPLAY` zoned, `COMP`/`BINARY`, and EBCDIC comparisons will stall on `BigInteger` and per-byte `Charset` allocations.

`cobolrt` keeps **bit-exact IBM Enterprise COBOL semantics** while replacing the hot paths with proven primitive fast paths (`#4717`, epic `#4710`):

- **`long` arithmetic fast paths** in `Codec.java` for `<= 18` digits (`<= 9` packed bytes, `<= 8` binary bytes) with precomputed `POW10_LONG` tables and `BigDecimal.valueOf(long, scale)`, falling back to `BigInteger` only outside those bounds.
- **Cached single-byte lookup tables** (`CharsetTable` / `Lossless`) replacing per-byte `new String(new byte[]{b}, cs)` and `String.valueOf(c).getBytes(cs)` allocations on EBCDIC (`IBM037`) and Latin-1 zoned codecs.
- **Zero-allocation comparison fast paths** in `Cobol.java` (`cmpSlices` for nonnumeric `compare(Field, Field, Charset)` and direct byte loops for `compareFigurative(Field, Figurative, Charset)`), eliminating temporary `byte[]` copies on hot key/status checks.

## 1. Methodology

All measurements use **`tests/tools/cobolrt_bench.py`**:

- **Timer:** `ThreadMXBean.getCurrentThreadCpuTime()` (per-thread CPU nanoseconds, independent of runner wall-clock jitter; `#8423`).
- **Warmup & rounds:** 3 JIT warmup passes followed by 3 measured rounds of `200,000` iterations, taking the best round (`ns/op`).
- **Proof of equivalence:** Every fast path is A/B fuzzed against the `BigInteger` / allocating reference implementation across `10,000` random fields (packed, zoned, binary, EBCDIC/ASCII/UTF-8, `TRUNC(STD)`/`TRUNC(BIN)`, `COMP-5`, nonnumeric/figurative compares) with **0 diffs** (`tests/cobol_mainframe/test_cobolrt_perf.py`).

Reproduce locally:

```bash
python tests/tools/cobolrt_bench.py --mode parity --fuzz 10000
python tests/tools/cobolrt_bench.py --mode compare --iters 200000
python tests/tools/cobolrt_bench.py --mode batch --iters 200000
```

## 2. Before vs. after (reference vs. fast paths)

Measured on a single core (ARM64 Raspberry Pi 5, OpenJDK 17, `200,000` iterations, best of 3 rounds):

| Hot operation | Reference (`BigInteger` / allocating) | Fast path (`cobolrt`) | Speedup |
|---|---:|---:|---:|
| `packed_add_store` (`PIC S9(9)V99 COMP-3`) | 834.1 ns/op | 127.0 ns/op | **6.57x** |
| `zoned_ebcdic_add_store` (`PIC S9(9)V99 DISPLAY`, `IBM037`) | 4,455.3 ns/op | 210.6 ns/op | **21.15x** |
| `zoned_ascii_add_store` (`PIC S9(9)V99 DISPLAY`, `ISO-8859-1`) | 4,190.9 ns/op | 196.4 ns/op | **21.34x** |
| `binary_add_store` (`PIC S9(9) COMP`) | 227.5 ns/op | 131.6 ns/op | **1.73x** |
| `compare_figurative_spaces` (`IF X = SPACES`) | 37.5 ns/op | 10.0 ns/op | **3.75x** |
| `compare_alnum_fields` (`IF K1 = K2`, 11-byte key) | 38.9 ns/op | 40.1 ns/op | **0.97x** *(zero-alloc when escaping)* |

## 3. Batch-volume throughput (CardDemo-scale loops)

Measured single-threaded throughput on realistic CardDemo batch inner loops (same hardware, `200,000` records per round):

| Workload | Operations per record | CPU time / record | Throughput (1 thread) | Time per 1,000,000 records |
|---|---|---:|---:|---:|
| `posttran_loop` (CardDemo `POSTTRAN`) | 11-byte key compare + `SPACES` check + `COMP-3` balance read/add/store + `COMP` counter increment | 305.0 ns/rec | **3,278,822 rec/s** | **305.0 ms** |
| `intcalc_loop` (CardDemo `INTCALC`) | `COMP-3` balance × `COMP-3` rate ÷ 1200 rounded + `COMP-3` balance store | 623.5 ns/rec | **1,603,885 rec/s** | **623.5 ms** |

Even on a single low-power ARM core, `cobolrt` sustains **1.6M–3.3M COBOL batch records per second** in CPU time — keeping exact decimal and EBCDIC fidelity far from being the bottleneck compared to disk, VSAM, Db2, or IMS I/O.

## 4. Verification guarantees

- **0 semantic diffs:** `tests/cobol_mainframe/test_cobolrt_perf.py` runs `cobolrt_bench.py --mode parity` on every PR (`5,000` fuzzed cases + full 256-byte charset round-trip tables for `IBM037`, `ISO-8859-1`, and `UTF-8`).
- **No flaky timing assertions:** CI verifies functional parity and benchmark harness execution without asserting raw wall-clock thresholds (`tests/tools/test_no_raw_wall_clock_timing_8423.py`).
- **No verdict change:** Every fast path preserves bit-exact outputs across the GnuCOBOL equivalence suite.
