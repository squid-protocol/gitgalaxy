"""CPU-time microbenchmark and A/B parity harness for cobolrt (#4717, #8423).

Measures per-thread CPU time (ThreadMXBean.getCurrentThreadCpuTime) after JIT warmup,
taking the fastest of 3 rounds so measurements are independent of wall-clock runner load.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
RT = REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"

BENCH_JAVA = r"""package ggtest.cobolrt;

import java.lang.management.ManagementFactory;
import java.lang.management.ThreadMXBean;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Random;

public final class CobolrtBench {
    private static final ThreadMXBean TMX = ManagementFactory.getThreadMXBean();

    private static long cpuNanos() {
        return TMX.isCurrentThreadCpuTimeSupported() ? TMX.getCurrentThreadCpuTime() : System.nanoTime();
    }

    @FunctionalInterface
    interface BenchOp {
        long run(int iters);
    }

    private static double measureNsPerOp(String name, int warmup, int iters, int rounds, BenchOp op) {
        long sink = 0;
        for (int w = 0; w < 3; w++) {
            sink ^= op.run(warmup);
        }
        long bestNs = Long.MAX_VALUE;
        for (int r = 0; r < rounds; r++) {
            long t0 = cpuNanos();
            sink ^= op.run(iters);
            long dt = cpuNanos() - t0;
            if (dt < bestNs) bestNs = dt;
        }
        double nsPerOp = (double) bestNs / iters;
        System.out.printf("BENCH %-26s %8.1f ns/op  (best of %d x %d, sink=%d)%n",
                name, nsPerOp, rounds, iters, sink & 0xFF);
        return nsPerOp;
    }

    public static void runBench(int iters) {
        Charset ebcdic = Cobol.recordCharset(Charset.forName("IBM037"));
        Charset latin1 = Cobol.recordCharset(StandardCharsets.ISO_8859_1);

        Storage sPack = new Storage(6);
        Field fPack = Field.packed(sPack, 0, 11, 2, true);
        Cobol.store(fPack, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZonedE = new Storage(11);
        Field fZonedE = Field.zoned(sZonedE, 0, 11, 2, true, false, false);
        Cobol.store(fZonedE, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZonedA = new Storage(11);
        Field fZonedA = Field.zoned(sZonedA, 0, 11, 2, true, false, false);
        Cobol.store(fZonedA, new BigDecimal("12345.67"), false, latin1);

        Storage sBin = new Storage(4);
        Field fBin = Field.binary(sBin, 0, 9, 0, true, false);
        Cobol.store(fBin, new BigDecimal("12345"), false, ebcdic);

        BigDecimal delta = new BigDecimal("1.05");
        BigDecimal deltaInt = new BigDecimal("1");
        int warmup = Math.min(20_000, Math.max(1_000, iters / 10));

        measureNsPerOp("packed_add_store", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                BigDecimal v = Cobol.num(fPack, ebcdic);
                BigDecimal r = Cobol.add(v, delta);
                Cobol.store(fPack, r, false, ebcdic);
                acc += sPack.bytes[5] & 0xFF;
            }
            return acc;
        });

        measureNsPerOp("zoned_ebcdic_add_store", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                BigDecimal v = Cobol.num(fZonedE, ebcdic);
                BigDecimal r = Cobol.add(v, delta);
                Cobol.store(fZonedE, r, false, ebcdic);
                acc += sZonedE.bytes[10] & 0xFF;
            }
            return acc;
        });

        measureNsPerOp("zoned_ascii_add_store", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                BigDecimal v = Cobol.num(fZonedA, latin1);
                BigDecimal r = Cobol.add(v, delta);
                Cobol.store(fZonedA, r, false, latin1);
                acc += sZonedA.bytes[10] & 0xFF;
            }
            return acc;
        });

        measureNsPerOp("binary_add_store", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                BigDecimal v = Cobol.num(fBin, ebcdic);
                BigDecimal r = Cobol.add(v, deltaInt);
                Cobol.store(fBin, r, false, ebcdic);
                acc += sBin.bytes[3] & 0xFF;
            }
            return acc;
        });

        measureNsPerOp("move_zoned_to_packed", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move(fZonedE, fPack, ebcdic);
                acc += sPack.bytes[5] & 0xFF;
            }
            return acc;
        });

        measureNsPerOp("move_packed_to_zoned", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move(fPack, fZonedE, ebcdic);
                acc += sZonedE.bytes[10] & 0xFF;
            }
            return acc;
        });
    }

    public static void runTelemetryBench(int iters) {
        Charset ebcdic = Cobol.recordCharset(Charset.forName("IBM037"));
        Storage sPack = new Storage(6);
        Field fPack = Field.packed(sPack, 0, 11, 2, true);
        Cobol.store(fPack, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZonedE = new Storage(11);
        Field fZonedE = Field.zoned(sZonedE, 0, 11, 2, true, false, false);
        Cobol.store(fZonedE, new BigDecimal("12345.67"), false, ebcdic);

        Storage sBin = new Storage(4);
        Field fBin = Field.binary(sBin, 0, 9, 0, true, false);
        Cobol.store(fBin, new BigDecimal("12345"), false, ebcdic);

        Storage sA = new Storage(8);
        Field fA = Field.alphanumeric(sA, 0, 8, false);
        Cobol.move("ABCDEF01", fA, ebcdic);
        Storage sB = new Storage(8);
        Field fB = Field.alphanumeric(sB, 0, 8, false);
        Cobol.move("ABCDEF02", fB, ebcdic);

        BigDecimal delta = new BigDecimal("1.05");
        BigDecimal deltaInt = new BigDecimal("1");
        int warmup = Math.min(20_000, Math.max(1_000, iters / 10));

        String[] names = {"packed_add_store", "zoned_ebcdic_add_store", "binary_add_store", "compare_alnum"};
        BenchOp[] ops = {
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fPack, ebcdic);
                    BigDecimal r = Cobol.add(v, delta);
                    Cobol.store(fPack, r, false, ebcdic);
                    acc += sPack.bytes[5] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fZonedE, ebcdic);
                    BigDecimal r = Cobol.add(v, delta);
                    Cobol.store(fZonedE, r, false, ebcdic);
                    acc += sZonedE.bytes[10] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fBin, ebcdic);
                    BigDecimal r = Cobol.add(v, deltaInt);
                    Cobol.store(fBin, r, false, ebcdic);
                    acc += sBin.bytes[3] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += Cobol.compare(fA, fB, ebcdic);
                }
                return acc;
            }
        };

        boolean prev = RuleTelemetry.swapEnabled(false);
        try {
            for (int i = 0; i < names.length; i++) {
                RuleTelemetry.swapEnabled(false);
                RuleTelemetry.reset();
                double offNs = measureNsPerOp(names[i] + "[off]", warmup, iters, 3, ops[i]);
                RuleTelemetry.swapEnabled(true);
                RuleTelemetry.reset();
                double onNs = measureNsPerOp(names[i] + "[on]", warmup, iters, 3, ops[i]);
                double deltaNs = onNs - offNs;
                double pct = offNs > 0 ? (deltaNs / offNs) * 100.0 : 0.0;
                System.out.printf("TELEMETRY_OVERHEAD %-24s off=%7.1f ns/op  on=%7.1f ns/op  delta=%+6.1f ns/op (%+5.1f%%)%n",
                        names[i], offNs, onNs, deltaNs, pct);
            }
        } finally {
            RuleTelemetry.swapEnabled(prev);
            RuleTelemetry.reset();
        }
    }

    private static int refCompareFields(Field a, Field b, Charset cs) {
        byte[] ab = a.raw();
        byte[] bb = b.raw();
        byte sp = Codec.space(cs);
        int n = Math.max(ab.length, bb.length);
        for (int i = 0; i < n; i++) {
            int x = (i < ab.length ? ab[i] : sp) & 0xFF;
            int y = (i < bb.length ? bb[i] : sp) & 0xFF;
            if (x != y) return x < y ? -1 : 1;
        }
        return 0;
    }

    private static int refCompareFigurative(Field a, Figurative f, Charset cs) {
        byte[] ab = a.raw();
        byte[] bb = new byte[a.len];
        byte fill = switch (f) {
            case SPACES -> Codec.space(cs);
            case ZEROS -> Codec.by('0', cs);
            case LOW_VALUES -> 0x00;
            case HIGH_VALUES -> (byte) 0xFF;
            case QUOTES -> Codec.by('"', cs);
        };
        Arrays.fill(bb, fill);
        int n = Math.max(ab.length, bb.length);
        for (int i = 0; i < n; i++) {
            int x = ab[i] & 0xFF;
            int y = bb[i] & 0xFF;
            if (x != y) return x < y ? -1 : 1;
        }
        return 0;
    }

    private static int refCompareFieldString(Field a, String s, Charset cs) {
        byte[] ab = a.raw();
        byte[] bb = s.getBytes(cs);
        byte sp = Codec.space(cs);
        int n = Math.max(ab.length, bb.length);
        for (int i = 0; i < n; i++) {
            int x = (i < ab.length ? ab[i] : sp) & 0xFF;
            int y = (i < bb.length ? bb[i] : sp) & 0xFF;
            if (x != y) return x < y ? -1 : 1;
        }
        return 0;
    }

    private static void refMoveStringToAlnum(String s, Field to, Charset cs) {
        byte[] src = s.getBytes(cs);
        byte sp = Codec.space(cs);
        for (int i = 0; i < to.len; i++) {
            to.st.bytes[to.at() + i] = i < src.length ? src[i] : sp;
        }
    }

    private static void refMoveDecimalToNumeric(BigDecimal v, Field to, Charset cs) {
        BigDecimal scaled = v.setScale(to.scale, java.math.RoundingMode.DOWN);
        refWrite(to, scaled.abs().unscaledValue(), v.signum() < 0, cs);
    }

    public static void runCompareBench(int iters) {
        Charset ebcdic = Cobol.recordCharset(Charset.forName("IBM037"));
        Charset latin1 = Cobol.recordCharset(StandardCharsets.ISO_8859_1);

        Storage sPack = new Storage(6);
        Field fPack = Field.packed(sPack, 0, 11, 2, true);
        Cobol.store(fPack, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZonedE = new Storage(11);
        Field fZonedE = Field.zoned(sZonedE, 0, 11, 2, true, false, false);
        Cobol.store(fZonedE, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZonedA = new Storage(11);
        Field fZonedA = Field.zoned(sZonedA, 0, 11, 2, true, false, false);
        Cobol.store(fZonedA, new BigDecimal("12345.67"), false, latin1);

        Storage sBin = new Storage(4);
        Field fBin = Field.binary(sBin, 0, 9, 0, true, false);
        Cobol.store(fBin, new BigDecimal("12345"), false, ebcdic);

        Storage sA = new Storage(11);
        Field fA = Field.alphanumeric(sA, 0, 11, false);
        Cobol.move("00001234567", fA, ebcdic);
        Storage sB = new Storage(11);
        Field fB = Field.alphanumeric(sB, 0, 11, false);
        Cobol.move("00001234568", fB, ebcdic);

        Storage sSp = new Storage(8);
        Field fSp = Field.alphanumeric(sSp, 0, 8, false);
        Cobol.moveFigurative(Figurative.SPACES, fSp, ebcdic);

        Storage sStatus = new Storage(2);
        Field fStatus = Field.alphanumeric(sStatus, 0, 2, false);
        Cobol.move("00", fStatus, ebcdic);

        Storage sFlag = new Storage(1);
        Field fFlag = Field.alphanumeric(sFlag, 0, 1, false);

        BigDecimal delta = new BigDecimal("1.05");
        BigDecimal deltaInt = new BigDecimal("1");
        BigDecimal litAmt = new BigDecimal("12345.67");
        int warmup = Math.min(20_000, Math.max(1_000, iters / 10));

        String[] names = {
            "packed_add_store",
            "zoned_ebcdic_add_store",
            "zoned_ascii_add_store",
            "binary_add_store",
            "compare_alnum_fields",
            "compare_figurative_spaces",
            "compare_field_string",
            "move_string_to_alnum",
            "move_decimal_to_packed"
        };
        BenchOp[] refOps = {
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = refReadAny(fPack, ebcdic).value();
                    BigDecimal r = v.add(delta).setScale(2, java.math.RoundingMode.DOWN);
                    refWrite(fPack, r.abs().unscaledValue(), r.signum() < 0, ebcdic);
                    acc += sPack.bytes[5] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = refReadAny(fZonedE, ebcdic).value();
                    BigDecimal r = v.add(delta).setScale(2, java.math.RoundingMode.DOWN);
                    refWrite(fZonedE, r.abs().unscaledValue(), r.signum() < 0, ebcdic);
                    acc += sZonedE.bytes[10] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = refReadAny(fZonedA, latin1).value();
                    BigDecimal r = v.add(delta).setScale(2, java.math.RoundingMode.DOWN);
                    refWrite(fZonedA, r.abs().unscaledValue(), r.signum() < 0, latin1);
                    acc += sZonedA.bytes[10] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = refReadAny(fBin, ebcdic).value();
                    BigDecimal r = v.add(deltaInt).setScale(0, java.math.RoundingMode.DOWN);
                    refWrite(fBin, r.abs().unscaledValue(), r.signum() < 0, ebcdic);
                    acc += sBin.bytes[3] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += refCompareFields(fA, fB, ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += refCompareFigurative(fSp, Figurative.SPACES, ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += refCompareFieldString(fStatus, "00", ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    refMoveStringToAlnum("Y", fFlag, ebcdic);
                    acc += sFlag.bytes[0] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    refMoveDecimalToNumeric(litAmt, fPack, ebcdic);
                    acc += sPack.bytes[5] & 0xFF;
                }
                return acc;
            }
        };
        BenchOp[] fastOps = {
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fPack, ebcdic);
                    BigDecimal r = Cobol.add(v, delta);
                    Cobol.store(fPack, r, false, ebcdic);
                    acc += sPack.bytes[5] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fZonedE, ebcdic);
                    BigDecimal r = Cobol.add(v, delta);
                    Cobol.store(fZonedE, r, false, ebcdic);
                    acc += sZonedE.bytes[10] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fZonedA, latin1);
                    BigDecimal r = Cobol.add(v, delta);
                    Cobol.store(fZonedA, r, false, latin1);
                    acc += sZonedA.bytes[10] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    BigDecimal v = Cobol.num(fBin, ebcdic);
                    BigDecimal r = Cobol.add(v, deltaInt);
                    Cobol.store(fBin, r, false, ebcdic);
                    acc += sBin.bytes[3] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += Cobol.compare(fA, fB, ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += Cobol.compareFigurative(fSp, Figurative.SPACES, ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    acc += Cobol.compare(fStatus, "00", ebcdic);
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    Cobol.move("Y", fFlag, ebcdic);
                    acc += sFlag.bytes[0] & 0xFF;
                }
                return acc;
            },
            n -> {
                long acc = 0;
                for (int i = 0; i < n; i++) {
                    Cobol.move(litAmt, fPack, ebcdic);
                    acc += sPack.bytes[5] & 0xFF;
                }
                return acc;
            }
        };

        for (int i = 0; i < names.length; i++) {
            double refNs = measureNsPerOp(names[i] + "[ref]", warmup, iters, 3, refOps[i]);
            double fastNs = measureNsPerOp(names[i] + "[fast]", warmup, iters, 3, fastOps[i]);
            double speedup = fastNs > 0 ? refNs / fastNs : 0.0;
            System.out.printf("COMPARE %-26s ref=%8.1f ns/op  fast=%8.1f ns/op  speedup=%5.2fx%n",
                    names[i], refNs, fastNs, speedup);
        }
    }

    public static void runBatchBench(int iters) {
        Charset ebcdic = Cobol.recordCharset(Charset.forName("IBM037"));
        int warmup = Math.min(20_000, Math.max(1_000, iters / 10));

        // CardDemo POSTTRAN-style record loop: key compare + packed balance update + binary counter + status check
        Storage sAcctKey = new Storage(11);
        Field fAcctKey = Field.alphanumeric(sAcctKey, 0, 11, false);
        Cobol.move("00001234567", fAcctKey, ebcdic);
        Storage sTranKey = new Storage(11);
        Field fTranKey = Field.alphanumeric(sTranKey, 0, 11, false);
        Cobol.move("00001234567", fTranKey, ebcdic);
        Storage sBal = new Storage(6);
        Field fBal = Field.packed(sBal, 0, 10, 2, true);
        Cobol.store(fBal, new BigDecimal("5000.00"), false, ebcdic);
        Storage sAmt = new Storage(6);
        Field fAmt = Field.packed(sAmt, 0, 9, 2, true);
        Cobol.store(fAmt, new BigDecimal("19.95"), false, ebcdic);
        Storage sCnt = new Storage(4);
        Field fCnt = Field.binary(sCnt, 0, 9, 0, true, false);
        Cobol.store(fCnt, BigDecimal.ZERO, false, ebcdic);
        Storage sStat = new Storage(2);
        Field fStat = Field.alphanumeric(sStat, 0, 2, false);
        Cobol.moveFigurative(Figurative.SPACES, fStat, ebcdic);

        double posttranNs = measureNsPerOp("batch_posttran_record", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                if (Cobol.compare(fAcctKey, fTranKey, ebcdic) == 0
                        && Cobol.compareFigurative(fStat, Figurative.SPACES, ebcdic) == 0) {
                    BigDecimal bal = Cobol.num(fBal, ebcdic);
                    BigDecimal amt = Cobol.num(fAmt, ebcdic);
                    Cobol.store(fBal, Cobol.add(bal, amt), false, ebcdic);
                    Cobol.store(fCnt, Cobol.add(Cobol.num(fCnt, ebcdic), BigDecimal.ONE), false, ebcdic);
                }
                acc += sBal.bytes[5] & 0xFF;
            }
            return acc;
        });
        System.out.printf("BATCH   %-26s %8.1f ns/rec  %10.0f rec/s  %6.1f ms per 1M records%n",
                "posttran_loop", posttranNs, 1e9 / posttranNs, posttranNs);

        // CardDemo INTCALC-style record loop: packed balance * packed rate / 1200 rounded + balance update
        Storage sRate = new Storage(4);
        Field fRate = Field.packed(sRate, 0, 7, 4, true);
        Cobol.store(fRate, new BigDecimal("18.9900"), false, ebcdic);
        BigDecimal d1200 = new BigDecimal("1200");
        double intcalcNs = measureNsPerOp("batch_intcalc_record", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                BigDecimal bal = Cobol.num(fBal, ebcdic);
                BigDecimal rate = Cobol.num(fRate, ebcdic);
                BigDecimal interest = Cobol.divide(Cobol.multiply(bal, rate), d1200);
                Cobol.store(fBal, Cobol.add(bal, interest), true, ebcdic);
                acc += sBal.bytes[5] & 0xFF;
            }
            return acc;
        });
        System.out.printf("BATCH   %-26s %8.1f ns/rec  %10.0f rec/s  %6.1f ms per 1M records%n",
                "intcalc_loop", intcalcNs, 1e9 / intcalcNs, intcalcNs);
    }

    public static void runProfileBench(int iters) {
        Charset ebcdic = Cobol.recordCharset(Charset.forName("IBM037"));
        int warmup = Math.min(20_000, Math.max(1_000, iters / 10));

        Storage sStatus = new Storage(2);
        Field fStatus = Field.alphanumeric(sStatus, 0, 2, false);
        Cobol.move("00", fStatus, ebcdic);

        Storage sFlag = new Storage(1);
        Field fFlag = Field.alphanumeric(sFlag, 0, 1, false);

        Storage sAcct = new Storage(11);
        Field fAcct = Field.alphanumeric(sAcct, 0, 11, false);
        Cobol.move("00001234567", fAcct, ebcdic);

        Storage sBin = new Storage(4);
        Field fBin = Field.binary(sBin, 0, 9, 0, true, false);

        Storage sPack = new Storage(6);
        Field fPack = Field.packed(sPack, 0, 11, 2, true);
        Cobol.store(fPack, new BigDecimal("12345.67"), false, ebcdic);

        Storage sZoned = new Storage(11);
        Field fZoned = Field.zoned(sZoned, 0, 11, 2, true, false, false);
        Cobol.store(fZoned, new BigDecimal("12345.67"), false, ebcdic);

        Storage sEd = new Storage(13);
        Field fEd = Field.numericEdited(sEd, 0, 13, "$$$,$$$,$$9.99", false);
        BigDecimal amt = new BigDecimal("12345.67");
        BigDecimal ymd = new BigDecimal("20261209");

        measureNsPerOp("compare_field_string", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Cobol.compare(fStatus, "00", ebcdic);
            return acc;
        });
        measureNsPerOp("move_string_to_alnum", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move("Y", fFlag, ebcdic);
                acc += sFlag.bytes[0] & 0xFF;
            }
            return acc;
        });
        measureNsPerOp("move_decimal_to_binary", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move(BigDecimal.ZERO, fBin, ebcdic);
                acc += sBin.bytes[3] & 0xFF;
            }
            return acc;
        });
        measureNsPerOp("move_decimal_to_packed", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move(amt, fPack, ebcdic);
                acc += sPack.bytes[5] & 0xFF;
            }
            return acc;
        });
        measureNsPerOp("edit_currency_format", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) {
                Cobol.move(amt, fEd, ebcdic);
                acc += sEd.bytes[12] & 0xFF;
            }
            return acc;
        });
        measureNsPerOp("is_numeric_zoned", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Cobol.isNumeric(fZoned, ebcdic) ? 1 : 0;
            return acc;
        });
        measureNsPerOp("text_decode_ebcdic", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Cobol.text(fAcct, ebcdic).charAt(0);
            return acc;
        });
        measureNsPerOp("display_text_packed", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Cobol.displayText(fPack, ebcdic).charAt(0);
            return acc;
        });
        measureNsPerOp("funcs_integer_of_date", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Funcs.integerOfDate(ymd).intValue();
            return acc;
        });
        measureNsPerOp("funcs_numval", warmup, iters, 3, n -> {
            long acc = 0;
            for (int i = 0; i < n; i++) acc += Funcs.numval("  12345.67 ").intValue();
            return acc;
        });
    }

    // Reference BigInteger-only Codec implementation for A/B parity verification
    private static char refCh(byte b, Charset cs) {
        return new String(new byte[] {b}, cs).charAt(0);
    }

    private static byte refBy(char c, Charset cs) {
        return String.valueOf(c).getBytes(cs)[0];
    }

    private static int[] refZonedDigit(byte b, Charset cs, boolean overpunch) {
        char c = refCh(b, cs);
        if (c >= '0' && c <= '9') return new int[] {c - '0', 0, 0};
        if (overpunch) {
            int p = Codec.POSITIVE.indexOf(c);
            if (p >= 0) return new int[] {p, 0, 1};
            int n = Codec.NEGATIVE.indexOf(c);
            if (n >= 0) return new int[] {n, 1, 0};
        }
        return new int[] {b & 0x0F, 0, 0};
    }

    private static Codec.Num refReadAny(Field f, Charset cs) {
        byte[] d = f.st.bytes;
        switch (f.kind) {
            case NUMERIC_DISPLAY: {
                boolean neg = false;
                int start = f.at();
                int n = f.digits;
                if (f.signSeparate) {
                    int sp = f.signLeading ? f.at() : f.at() + f.digits;
                    neg = refCh(d[sp], cs) == '-';
                    if (f.signLeading) start = f.at() + 1;
                }
                BigInteger v = BigInteger.ZERO;
                for (int i = 0; i < n; i++) {
                    boolean signPos = f.signed && !f.signSeparate && (f.signLeading ? i == 0 : i == n - 1);
                    int[] z = refZonedDigit(d[start + i], cs, signPos);
                    if (signPos && z[1] == 1) neg = true;
                    v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf(z[0]));
                }
                return new Codec.Num(v, f.scale, neg && f.signed);
            }
            case NUMERIC_PACKED: {
                BigInteger v = BigInteger.ZERO;
                for (int i = 0; i < f.len; i++) {
                    int b = d[f.at() + i] & 0xFF;
                    v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf(Math.min(b >> 4, 9)));
                    if (i < f.len - 1) v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf(Math.min(b & 0x0F, 9)));
                }
                int sign = d[f.at() + f.len - 1] & 0x0F;
                return new Codec.Num(v, f.scale, f.signed && (sign == 0x0D || sign == 0x0B));
            }
            case NUMERIC_BINARY: {
                byte[] b = new byte[f.len];
                for (int i = 0; i < f.len; i++) {
                    b[i] = Codec.littleEndian(f) ? d[f.at() + f.len - 1 - i] : d[f.at() + i];
                }
                BigInteger v = f.signed ? new BigInteger(b) : new BigInteger(1, b);
                return new Codec.Num(v.abs(), f.scale, v.signum() < 0);
            }
            default:
                throw new IllegalArgumentException();
        }
    }

    private static void refWrite(Field f, BigInteger m, boolean neg, Charset cs) {
        byte[] d = f.st.bytes;
        BigInteger limit = BigInteger.TEN.pow(f.digits);
        switch (f.kind) {
            case NUMERIC_DISPLAY: {
                String s = m.mod(limit).toString();
                s = "0".repeat(f.digits - s.length()) + s;
                boolean negative = neg && f.signed;
                int start = f.at();
                if (f.signSeparate) {
                    int sp = f.signLeading ? f.at() : f.at() + f.digits;
                    d[sp] = refBy(negative ? '-' : '+', cs);
                    if (f.signLeading) start = f.at() + 1;
                }
                for (int i = 0; i < f.digits; i++) {
                    char c = s.charAt(i);
                    boolean signPos = f.signed && !f.signSeparate && (f.signLeading ? i == 0 : i == f.digits - 1);
                    if (signPos) c = (negative ? Codec.NEGATIVE : Codec.POSITIVE).charAt(c - '0');
                    d[start + i] = refBy(c, cs);
                }
                return;
            }
            case NUMERIC_PACKED: {
                String s = m.mod(limit).toString();
                int n = f.len * 2 - 1;
                s = "0".repeat(n - s.length()) + s;
                int sign = !f.signed ? 0x0F : neg ? 0x0D : 0x0C;
                for (int i = 0; i < f.len; i++) {
                    int hi = s.charAt(2 * i) - '0';
                    int lo = i < f.len - 1 ? s.charAt(2 * i + 1) - '0' : sign;
                    d[f.at() + i] = (byte) ((hi << 4) | lo);
                }
                return;
            }
            case NUMERIC_BINARY: {
                if (Codec.pastPictureUnderOpt(f, m)) throw Codec.truncOptUnpredictable(f, m, neg);
                BigInteger v = f.nativeBin || !Codec.truncBinary() ? m : m.mod(limit);
                if (neg && f.signed) v = v.negate();
                byte[] b = v.toByteArray();
                byte fill = (byte) (v.signum() < 0 ? 0xFF : 0x00);
                for (int i = 0; i < f.len; i++) {
                    int from = b.length - f.len + i;
                    byte x = from >= 0 ? b[from] : fill;
                    d[Codec.littleEndian(f) ? f.at() + f.len - 1 - i : f.at() + i] = x;
                }
                return;
            }
            default:
                throw new IllegalArgumentException();
        }
    }

    private static boolean refFits(Field f, BigInteger magnitude, boolean neg) {
        if (f.kind == Field.Kind.NUMERIC_BINARY && (f.nativeBin || !Codec.truncBinary())) {
            int bits = f.len * 8;
            BigInteger v = neg && f.signed ? magnitude.negate() : magnitude;
            BigInteger lo = f.signed ? BigInteger.ONE.shiftLeft(bits - 1).negate() : BigInteger.ZERO;
            BigInteger hi = f.signed ? BigInteger.ONE.shiftLeft(bits - 1).subtract(BigInteger.ONE)
                    : BigInteger.ONE.shiftLeft(bits).subtract(BigInteger.ONE);
            return v.compareTo(lo) >= 0 && v.compareTo(hi) <= 0;
        }
        return magnitude.compareTo(BigInteger.TEN.pow(f.digits)) < 0;
    }

    public static void runParity(int fuzzCount) {
        Charset[] charsets = {
            Cobol.recordCharset(Charset.forName("IBM037")),
            Cobol.recordCharset(StandardCharsets.ISO_8859_1),
            StandardCharsets.UTF_8
        };
        Random rng = new Random(42L);
        int checked = 0;

        for (Charset cs : charsets) {
            for (int b = 0; b < 256; b++) {
                if (cs == StandardCharsets.UTF_8 && b >= 128) continue;
                byte bb = (byte) b;
                char c = Codec.ch(bb, cs);
                char rc = refCh(bb, cs);
                if (c != rc) {
                    throw new AssertionError("ch mismatch for " + cs + " byte " + b + ": " + (int) c + " vs " + (int) rc);
                }
                if (c != '\uFFFD' && Codec.by(c, cs) != refBy(c, cs)) {
                    throw new AssertionError("by mismatch for " + cs + " char " + (int) c);
                }
            }
        }

        for (int i = 0; i < fuzzCount; i++) {
            Charset cs = charsets[rng.nextInt(2)]; // IBM037 or ISO-8859-1 lossless
            boolean truncBin = rng.nextBoolean();
            boolean zosComp5 = rng.nextBoolean();
            CobolProfile.swap(new CobolProfile(
                    truncBin ? CobolProfile.TruncMode.STD : CobolProfile.TruncMode.BIN,
                    CobolProfile.NumprocMode.NOPFD,
                    CobolProfile.ArithMode.COMPAT,
                    zosComp5, false, false, "IBM037"));

            int kind = rng.nextInt(3);
            int digits = 1 + rng.nextInt(22);
            int scale = rng.nextInt(Math.min(digits + 1, 7));
            boolean signed = rng.nextBoolean();
            boolean signLeading = rng.nextBoolean();
            boolean signSeparate = rng.nextBoolean();
            boolean nativeBin = rng.nextBoolean();

            Storage st1;
            Storage st2;
            Field f1;
            Field f2;
            if (kind == 0) {
                int len = digits + (signed && signSeparate ? 1 : 0);
                st1 = new Storage(len);
                st2 = new Storage(len);
                f1 = Field.zoned(st1, 0, digits, scale, signed, signLeading, signSeparate);
                f2 = Field.zoned(st2, 0, digits, scale, signed, signLeading, signSeparate);
            } else if (kind == 1) {
                st1 = new Storage(digits / 2 + 1);
                st2 = new Storage(digits / 2 + 1);
                f1 = Field.packed(st1, 0, digits, scale, signed);
                f2 = Field.packed(st2, 0, digits, scale, signed);
            } else {
                digits = 1 + rng.nextInt(18);
                int len = digits <= 4 ? 2 : digits <= 9 ? 4 : 8;
                st1 = new Storage(len);
                st2 = new Storage(len);
                f1 = Field.binary(st1, 0, digits, scale, signed, nativeBin);
                f2 = Field.binary(st2, 0, digits, scale, signed, nativeBin);
            }

            // Test write + read + fits on edge & random BigIntegers
            BigInteger mag = switch (i % 6) {
                case 0 -> BigInteger.ZERO;
                case 1 -> BigInteger.ONE;
                case 2 -> BigInteger.TEN.pow(Math.min(digits, 18)).subtract(BigInteger.ONE);
                case 3 -> BigInteger.TEN.pow(Math.min(digits, 18));
                case 4 -> new BigInteger(63, rng);
                default -> new BigInteger(75, rng);
            };
            boolean neg = rng.nextBoolean();

            Codec.write(f1, mag, neg, cs);
            refWrite(f2, mag, neg, cs);
            if (!Arrays.equals(st1.bytes, st2.bytes)) {
                throw new AssertionError("write bytes mismatch at i=" + i + " kind=" + f1.kind
                        + " digits=" + digits + " signed=" + signed + " mag=" + mag + " neg=" + neg);
            }

            Codec.Num n1 = Codec.read(f1, cs);
            Codec.Num n2 = refReadAny(f2, cs);
            if (!n1.mag.equals(n2.mag) || n1.scale != n2.scale || n1.neg != n2.neg) {
                throw new AssertionError("read mismatch at i=" + i + " kind=" + f1.kind
                        + " got=(" + n1.mag + "," + n1.neg + ") ref=(" + n2.mag + "," + n2.neg + ")");
            }
            BigDecimal d1 = Codec.readDecimal(f1, cs);
            BigDecimal d2 = n2.value();
            if (d1.compareTo(d2) != 0 || d1.scale() != d2.scale()) {
                throw new AssertionError("readDecimal mismatch at i=" + i + " kind=" + f1.kind
                        + " got=" + d1 + " ref=" + d2);
            }

            if (Codec.fits(f1, mag, neg) != refFits(f2, mag, neg)) {
                throw new AssertionError("fits mismatch at i=" + i + " kind=" + f1.kind
                        + " digits=" + digits + " mag=" + mag + " neg=" + neg);
            }

            // Also fuzz zero-alloc compare(Field, Field, cs) and compareFigurative(Field, Figurative, cs)
            int la = rng.nextInt(16);
            int lb = rng.nextInt(16);
            Storage sa = new Storage(la + 4);
            Storage sb = new Storage(lb + 4);
            rng.nextBytes(sa.bytes);
            rng.nextBytes(sb.bytes);
            Field fa = Field.alphanumeric(sa, 2, la, false);
            Field fb = Field.alphanumeric(sb, 1, lb, false);
            if (Cobol.compare(fa, fb, cs) != refCompareFields(fa, fb, cs)) {
                throw new AssertionError("compare mismatch at i=" + i);
            }
            Figurative[] figs = Figurative.values();
            Figurative fg = figs[rng.nextInt(figs.length)];
            if (Cobol.compareFigurative(fa, fg, cs) != refCompareFigurative(fa, fg, cs)) {
                throw new AssertionError("compareFigurative mismatch at i=" + i + " fig=" + fg);
            }
            String lit = new String(sb.bytes, 1, lb, cs);
            if (Cobol.compare(fa, lit, cs) != refCompareFieldString(fa, lit, cs)) {
                throw new AssertionError("compare(Field,String) mismatch at i=" + i);
            }
            Storage sm1 = new Storage(la + 2);
            Storage sm2 = new Storage(la + 2);
            Field fm1 = Field.alphanumeric(sm1, 1, la, false);
            Field fm2 = Field.alphanumeric(sm2, 1, la, false);
            Cobol.move(lit, fm1, cs);
            refMoveStringToAlnum(lit, fm2, cs);
            if (!Arrays.equals(sm1.bytes, sm2.bytes)) {
                throw new AssertionError("move(String,Field) mismatch at i=" + i);
            }
            BigDecimal dec = new BigDecimal(neg ? mag.negate() : mag, scale);
            Cobol.move(dec, f1, cs);
            refMoveDecimalToNumeric(dec, f2, cs);
            if (!Arrays.equals(st1.bytes, st2.bytes)) {
                throw new AssertionError("move(BigDecimal,Field) mismatch at i=" + i + " kind=" + f1.kind);
            }
            checked++;
        }
        CobolProfile.swap(CobolProfile.defaults());
        System.out.println("PARITY OK: " + checked + " fuzzed cases + charset tables");
    }

    public static void main(String[] args) {
        String mode = args.length > 0 ? args[0] : "both";
        int iters = args.length > 1 ? Integer.parseInt(args[1]) : 200_000;
        int fuzz = args.length > 2 ? Integer.parseInt(args[2]) : 5_000;
        if ("parity".equals(mode) || "both".equals(mode)) {
            runParity(fuzz);
        }
        if ("bench".equals(mode) || "both".equals(mode)) {
            runBench(iters);
        }
        if ("compare".equals(mode)) {
            runCompareBench(iters);
        }
        if ("batch".equals(mode)) {
            runBatchBench(iters);
        }
        if ("profile".equals(mode)) {
            runProfileBench(iters);
        }
        if ("telemetry".equals(mode)) {
            runTelemetryBench(iters);
        }
    }
}
"""


def run(mode: str = "both", iters: int = 200_000, fuzz: int = 5_000) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        dst = tmp / "ggtest" / "cobolrt"
        for p in list(RT.glob("*.java")) + list((RT / "standalone").glob("*.java")):
            rel = p.relative_to(RT)
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(p.read_text().replace("__PACKAGE__", "ggtest"))
        (dst / "CobolrtBench.java").write_text(BENCH_JAVA)
        files = [str(p) for p in dst.rglob("*.java")]
        comp = subprocess.run(  # noqa: S603
            ["javac", "-encoding", "UTF-8", "-d", d, *files],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if comp.returncode != 0:
            raise RuntimeError(f"javac failed:\n{comp.stderr}")
        return subprocess.run(  # noqa: S603
            [
                "java",
                "-Dfile.encoding=UTF-8",
                "-Dstdout.encoding=UTF-8",
                "-cp",
                d,
                "ggtest.cobolrt.CobolrtBench",
                mode,
                str(iters),
                str(fuzz),
            ],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CPU-time benchmark and A/B parity harness for cobolrt")
    ap.add_argument("--mode", choices=("parity", "bench", "compare", "batch", "profile", "telemetry", "both"), default="both")
    ap.add_argument("--iters", type=int, default=200_000)
    ap.add_argument("--fuzz", type=int, default=5_000)
    args = ap.parse_args(argv)
    res = run(args.mode, args.iters, args.fuzz)
    if res.stdout:
        print(res.stdout, end="")
    if res.stderr:
        print(res.stderr, end="", file=sys.stderr)
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
