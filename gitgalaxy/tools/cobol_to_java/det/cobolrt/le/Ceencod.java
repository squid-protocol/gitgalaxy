package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.Field;

/** CEENCOD -- construct a case-1 LE condition token, the construction half of the condition model in {@link Ceecond}
 *  (register L8). */
public final class Ceencod {
    private Ceencod() {
    }

    private static UnsupportedOperationException refuse(String service, String what) {
        return new UnsupportedOperationException(service + ": " + what + " is not modelled");
    }

    /** A binary item (a halfword or a fullword, big-endian, signed) read by its bytes. */
    private static int binary(String service, Field f, String what) {
        if (f == null || (f.length() != 2 && f.length() != 4)) {
            throw refuse(service, what + " that is not a halfword or fullword binary item");
        }
        byte[] b = f.storage().bytes;
        int o = f.offset();
        return f.length() == 2 ? (short) (((b[o] & 0xFF) << 8) | (b[o + 1] & 0xFF))
                : ((b[o] & 0xFF) << 24) | ((b[o + 1] & 0xFF) << 16) | ((b[o + 2] & 0xFF) << 8) | (b[o + 3] & 0xFF);
    }

    /**
     * CEENCOD -- build a condition token (IBM Language Environment Programming Reference, "CEENCOD -- Construct a
     * condition token"; Programming Guide, Figure 74 "Language Environment condition token"):
     * {@code CALL "CEENCOD" USING c_1 c_2 case severity control facility_id i_s_info token fc}. A case-1 token is
     * severity (halfword), message number (halfword), one byte of case (B'01') / severity / control, the 3-character
     * facility id in EBCDIC, then the 4-byte ISI. The token and CEE000 (all zero) are the only results. Pure: no stack
     * frame is read. Refused by name: case 2 (class and cause codes), a severity above 4, a case-1 {@code c_1} that
     * differs from {@code severity}, a control other than 0 / 1, a facility id that is not three letters or digits, an
     * omitted token, and an argument that is not a halfword or fullword binary item. The binary items are read
     * big-endian (COMP / BINARY, never COMP-5). ASSUMED from the manuals, never z/OS-observed (register L8).
     */
    // [rule RT-LE-CONDITION-TOKEN]
    public static void call(Field c1, Field c2, Field kase, Field sev, Field control, Field facility, Field isi,
            Field token, Field fc, java.nio.charset.Charset cs) {
        final String s = "CEENCOD";
        int k = binary(s, kase, "a case argument");
        int sv = binary(s, sev, "a severity argument");
        int ctl = binary(s, control, "a control argument");
        int m1 = binary(s, c1, "c_1");
        int msg = binary(s, c2, "c_2");
        int info = binary(s, isi, "an i_s_info argument");
        if (token == null || token.length() != 12) {
            throw refuse(s, "an omitted or short condition token");
        }
        if (k != 1) {
            throw refuse(s, "a case-" + k + " token (only case 1 is)");
        }
        if (sv < 0 || sv > 4 || m1 != sv) {
            throw refuse(s, "a severity above 4, or a case-1 c_1 that differs from the severity");
        }
        if (ctl != 0 && ctl != 1) {
            throw refuse(s, "a control other than 0 or 1");
        }
        if (msg < 0 || msg > 0xFFFF) {
            throw refuse(s, "a message number outside 0 to 65535");
        }
        if (facility == null || facility.length() != 3) {
            throw refuse(s, "a facility id that is not three characters");
        }
        byte[] fb = new byte[3];
        System.arraycopy(facility.storage().bytes, facility.offset(), fb, 0, 3);
        String fid = new String(fb, cs);
        if (!fid.matches("[A-Za-z0-9]{3}")) {
            throw refuse(s, "a facility id that is not three letters or digits");
        }
        byte[] ebcdic = fid.toUpperCase(java.util.Locale.ROOT).getBytes(java.nio.charset.Charset.forName("IBM037"));
        byte[] b = token.storage().bytes;
        int o = token.offset();
        b[o] = 0;
        b[o + 1] = (byte) sv;
        b[o + 2] = (byte) (msg >> 8);
        b[o + 3] = (byte) msg;
        b[o + 4] = (byte) (0x40 | (sv << 3) | ctl);
        System.arraycopy(ebcdic, 0, b, o + 5, 3);
        b[o + 8] = (byte) (info >> 24);
        b[o + 9] = (byte) (info >> 16);
        b[o + 10] = (byte) (info >> 8);
        b[o + 11] = (byte) info;
        if (fc != null) {
            java.util.Arrays.fill(fc.storage().bytes, fc.offset(), fc.offset() + 12, (byte) 0);
        }
    }
}
