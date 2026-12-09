---
description: "CPU-time benchmarks, batch-volume throughput, and A/B parity proofs for cobolrt fast paths (#4717)."
---
# cobolrt performance & proven fast paths

Mainframe batch jobs process millions of records per window. A common concern with exact COBOL-in-Java runtimes is that byte-accurate `COMP-3`, `DISPLAY` zoned, `COMP`/`BINARY`, and EBCDIC comparisons will stall on `BigInteger` and per-byte `Charset` allocations.

`cobolrt` keeps **bit-exact IBM Enterprise COBOL semantics** while replacing the hot paths with proven primitive fast paths (`#4717`, epic `#4710`):

- **`long` arithmetic fast paths** in `Codec.java` for `<= 18` digits (`<= 9` packed bytes, `<= 8` binary bytes) with precomputed `POW10_LONG` tables and `BigDecimal.valueOf(long, scale)`, falling back to `BigInteger` only outside those bounds.
- **Cached single-byte lookup tables** (`CharsetTable` / `Lossless`) replacing per-byte `new String(new byte[]{b}, cs)` and `String.valueOf(c).getBytes(cs)` allocations on EBCDIC (`IBM037`) and Latin-1 zoned codecs.
- **Zero-allocation comparison & literal-move fast paths** in `Cobol.java` (`cmpSlices` for nonnumeric `compare(Field, Field, Charset)`, direct `Lossless.encodeChar` loops for `compare(Field, String, Charset)` and `move(String, Field, Charset)`, direct `Codec.write` for `move(BigDecimal, Field, Charset)`, and direct byte loops for `compareFigurative`), eliminating temporary `byte[]`, `Storage`, and `Field` allocations on hot key/status/flag operations.

## 1. Methodology

All measurements use **`tests/tools/cobolrt_bench.py`**:

- **Timer:** `ThreadMXBean.getCurrentThreadCpuTime()` (per-thread CPU nanoseconds, independent of runner wall-clock jitter; `#8423`).
- **Warmup & rounds:** 3 JIT warmup passes followed by 3 measured rounds of `200,000` iterations, taking the best round (`ns/op`).
- **Proof of equivalence:** Every fast path is A/B fuzzed against the `BigInteger` / allocating reference implementation across `10,000` random fields (packed, zoned, binary, EBCDIC/ASCII/UTF-8, `TRUNC(STD)`/`TRUNC(BIN)`, `COMP-5`, nonnumeric/figurative/string compares, and string/decimal moves) with **0 diffs** (`tests/cobol_mainframe/test_cobolrt_perf.py`).

Reproduce locally:

```bash
python tests/tools/cobolrt_bench.py --mode parity --fuzz 10000
python tests/tools/cobolrt_bench.py --mode compare --iters 200000
python tests/tools/cobolrt_bench.py --mode batch --iters 200000
python tests/tools/cobolrt_bench.py --mode profile --iters 200000
```

## 2. Before vs. after (reference vs. fast paths)

Measured on a single core (ARM64 Raspberry Pi 5, OpenJDK 17, `200,000` iterations, best of 3 rounds):

| Hot operation | Reference (`BigInteger` / allocating) | Fast path (`cobolrt`) | Speedup |
|---|---:|---:|---:|
| `packed_add_store` (`PIC S9(9)V99 COMP-3`) | 677.2 ns/op | 120.8 ns/op | **5.60x** |
| `zoned_ebcdic_add_store` (`PIC S9(9)V99 DISPLAY`, `IBM037`) | 3,418.1 ns/op | 205.6 ns/op | **16.63x** |
| `zoned_ascii_add_store` (`PIC S9(9)V99 DISPLAY`, `ISO-8859-1`) | 3,538.1 ns/op | 192.9 ns/op | **18.35x** |
| `binary_add_store` (`PIC S9(9) COMP`) | 200.5 ns/op | 137.6 ns/op | **1.46x** |
| `compare_alnum_fields` (`IF K1 = K2`, 11-byte key) | 38.5 ns/op | 32.9 ns/op | **1.17x** |
| `compare_figurative_spaces` (`IF X = SPACES`) | 37.4 ns/op | 15.1 ns/op | **2.48x** |
| `compare_field_string` (`IF STATUS = '00'`) | 140.0 ns/op | 14.8 ns/op | **9.49x** |
| `move_string_to_alnum` (`MOVE 'Y' TO FLAG`) | 127.1 ns/op | 7.4 ns/op | **17.12x** |
| `move_decimal_to_packed` (`MOVE 12345.67 TO P`) | 244.7 ns/op | 65.2 ns/op | **3.76x** |

## 3. Extended hotspot profile (`--mode profile`)

Broader profile across 10 common CICS and batch runtime operations (same hardware, `200,000` iterations, best of 3):

| Operation | CPU time | Notes |
|---|---:|---|
| `move_string_to_alnum` | 6.9 ns/op | Zero-alloc `Lossless.encodeChar` fast path |
| `compare_field_string` | 21.4 ns/op | Zero-alloc `Lossless.encodeChar` fast path |
| `move_decimal_to_binary` | 33.2 ns/op | Direct `Codec.write` fast path (down from 116.4 ns/op) |
| `is_numeric_zoned` | 40.7 ns/op | Validation class test |
| `funcs_integer_of_date` | 50.0 ns/op | `FUNCTION INTEGER-OF-DATE` |
| `text_decode_ebcdic` | 62.9 ns/op | 11-byte `IBM037` decode |
| `move_decimal_to_packed` | 72.0 ns/op | Direct `Codec.write` fast path (down from 338.5 ns/op) |
| `funcs_numval` | 107.2 ns/op | `FUNCTION NUMVAL` |
| `display_text_packed` | 199.8 ns/op | `DISPLAY` formatting |
| `edit_currency_format` | 835.0 ns/op | `$$$,$$$,$$9.99` numeric editing (cached `ParsedPic` + direct `edit()`, down from 1,343.0 ns/op) |

## 4. Batch-volume throughput (CardDemo-scale loops)

Measured single-threaded throughput on realistic CardDemo batch inner loops (same hardware, `200,000` records per round):

| Workload | Operations per record | CPU time / record | Throughput (1 thread) | Time per 1,000,000 records |
|---|---|---:|---:|---:|
| `posttran_loop` (CardDemo `POSTTRAN`) | 11-byte key compare + `SPACES` check + `COMP-3` balance read/add/store + `COMP` counter increment | 305.0 ns/rec | **3,278,822 rec/s** | **305.0 ms** |
| `intcalc_loop` (CardDemo `INTCALC`) | `COMP-3` balance × `COMP-3` rate ÷ 1200 rounded + `COMP-3` balance store | 623.5 ns/rec | **1,603,885 rec/s** | **623.5 ms** |

Even on a single low-power ARM core, `cobolrt` sustains **1.6M–3.3M COBOL batch records per second** in CPU time — keeping exact decimal and EBCDIC fidelity far from being the bottleneck compared to disk, VSAM, Db2, or IMS I/O.

## 5. Verification guarantees

- **0 semantic diffs:** `tests/cobol_mainframe/test_cobolrt_perf.py` runs `cobolrt_bench.py --mode parity` on every PR (`5,000` fuzzed cases + full 256-byte charset round-trip tables for `IBM037`, `ISO-8859-1`, and `UTF-8`).
- **No flaky timing assertions:** CI verifies functional parity and benchmark harness execution without asserting raw wall-clock thresholds (`tests/tools/test_no_raw_wall_clock_timing_8423.py`).
- **No verdict change:** Every fast path preserves bit-exact outputs across the GnuCOBOL equivalence suite.
