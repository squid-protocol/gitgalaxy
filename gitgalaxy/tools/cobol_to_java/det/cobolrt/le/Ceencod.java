package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.Field;

/** CEENCOD -- construct a case-1 LE condition token, the construction half of the condition model in {@link Ceecond}
 *  (register L8). The twin of the oracle's tests/equivalence/le/ceencod.c: the same bytes, the same refusals. */
public final class Ceencod {
    private Ceencod() {
    }

    private static UnsupportedOperationException refuse(String what) {
        return new UnsupportedOperationException("CEENCOD: " + what + " is not modelled");
    }

    /** A binary item of IBM's documented width (INT2: 2 bytes, INT4: 4), big-endian and signed, read by its bytes. */
    private static int binary(Field f, int width, String what) {
        if (f == null || f.length() != width) {
            throw refuse(what + " that is not a " + (width == 2 ? "halfword" : "fullword") + " binary item");
        }
        byte[] b = f.storage().bytes;
        int o = f.offset();
        return width == 2 ? (short) (((b[o] & 0xFF) << 8) | (b[o + 1] & 0xFF))
                : ((b[o] & 0xFF) << 24) | ((b[o + 1] & 0xFF) << 16) | ((b[o + 2] & 0xFF) << 8) | (b[o + 3] & 0xFF);
    }

    /**
     * CEENCOD -- build a condition token (IBM Language Environment Programming Reference, "CEENCOD -- Construct a
     * condition token"; Programming Guide, Figure 74 "Language Environment condition token"):
     * {@code CALL "CEENCOD" USING c_1 c_2 case severity control facility_id i_s_info token fc}, with c_1, c_2, case,
     * severity and control INT2, facility_id CHAR3, i_s_info INT4 and token / fc FEEDBACK (12 bytes). A case-1 token is
     * severity (halfword), message number (halfword), one byte of case (B'01') / severity / control, the 3-character
     * facility id in EBCDIC, then the 4-byte ISI. The token and CEE000 (all zero) are the only results. Pure: no stack
     * frame is read. Refused by name: an argument that is not of IBM's documented width, case 2 (class and cause codes),
     * a severity above 4, a case-1 {@code c_1} that differs from {@code severity}, a control other than 0 / 1, a message
     * number outside 0 to 32767, a facility id that is not three letters or digits, and an omitted or short token. The
     * binary items are read big-endian (COMP / BINARY, never COMP-5). ASSUMED from the manuals, never z/OS-observed
     * (register L8).
     */
    // [rule RT-LE-CONDITION-TOKEN]
    public static void call(Field c1, Field c2, Field kase, Field sev, Field control, Field facility, Field isi,
            Field token, Field fc, java.nio.charset.Charset cs) {
        int k = binary(kase, 2, "a case argument");
        int sv = binary(sev, 2, "a severity argument");
        int ctl = binary(control, 2, "a control argument");
        int m1 = binary(c1, 2, "c_1");
        int msg = binary(c2, 2, "c_2");
        int info = binary(isi, 4, "an i_s_info argument");
        if (token == null || token.length() != 12) {
            throw refuse("an omitted or short condition token");
        }
        if (fc != null && fc.length() != 12) {
            throw refuse("a feedback code that is not 12 bytes");
        }
        if (k != 1) {
            throw refuse("a case-" + k + " token (only case 1 is)");
        }
        if (sv < 0 || sv > 4 || m1 != sv) {
            throw refuse("a severity above 4, or a case-1 c_1 that differs from the severity");
        }
        if (ctl != 0 && ctl != 1) {
            throw refuse("a control other than 0 or 1");
        }
        if (msg < 0) {
            throw refuse("a message number outside 0 to 32767");
        }
        if (facility == null || facility.length() != 3) {
            throw refuse("a facility id that is not three characters");
        }
        byte[] fb = new byte[3];
        System.arraycopy(facility.storage().bytes, facility.offset(), fb, 0, 3);
        String fid = new String(fb, cs);
        if (!fid.matches("[A-Za-z0-9]{3}")) {
            throw refuse("a facility id that is not three letters or digits");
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
