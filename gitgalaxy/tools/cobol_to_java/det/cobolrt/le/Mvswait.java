package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.Field;

/**
 * MVSWAIT -- CardDemo's assembler wait routine (app/asm/MVSWAIT.asm), as the equivalence harness models it for the
 * COBOL side (tests/equivalence/le/mvswait.c): the same effect, and the same refusal (oracle_assumptions.md A1).
 *
 *   CALL 'MVSWAIT' USING MVSWAIT-TIME          (a fullword: hundredths of a second to wait)
 *
 * The assembler loads the fullword, starts an interval timer (ASMWAIT) and returns with R15 = 0, writing nothing to
 * the caller's storage. The wait is not observable in any output a proof compares, so it is not slept: the call
 * returns at once with RETURN-CODE 0. An argument shorter than the fullword the assembler loads is refused.
 *
 * Harness side channel (#11193): when -Dgitgalaxy.mvswait.out names a file, the fullword is appended to it as eight
 * hexadecimal digits and a newline, as the oracle's twin does, so the equivalence run compares the wait value. The
 * routine itself still writes nothing to the caller.
 */
public final class Mvswait {
    private static final int FULLWORD = 4;

    private Mvswait() {
    }

    // [rule RT-LE-MVSWAIT]
    public static void call(Field delay) {
        if (delay.length() < FULLWORD) {
            throw new UnsupportedOperationException(
                    "MVSWAIT: an argument shorter than the fullword the assembler loads is not modelled");
        }
        String out = System.getProperty("gitgalaxy.mvswait.out");
        if (out == null || out.isEmpty()) {
            return;
        }
        byte[] raw = delay.raw();
        StringBuilder line = new StringBuilder();
        for (int i = 0; i < FULLWORD; i++) {
            line.append(String.format("%02X", raw[i] & 0xFF));
        }
        try {
            java.nio.file.Files.write(java.nio.file.Paths.get(out), (line + "\n").getBytes(java.nio.charset.StandardCharsets.US_ASCII),
                    java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
        } catch (java.io.IOException e) {
            throw new java.io.UncheckedIOException(e);
        }
    }
}
