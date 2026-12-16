package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.Field;

/** CEECMI -- store and load message insert data, the step between {@link Ceencod} and CEESGL (register L8). The twin
 *  of CEECMI in the oracle's tests/equivalence/le_conditions/ceecond.c: the same token bytes, the same refusals. */
public final class Ceecmi {
    /** The instance ids this thread has issued are 1 to the value held. */
    private static final ThreadLocal<int[]> ISSUED = ThreadLocal.withInitial(() -> new int[1]);

    private Ceecmi() {
    }

    private static UnsupportedOperationException refuse(String what) {
        return new UnsupportedOperationException("CEECMI: " + what + " is not modelled");
    }

    /** A binary item of IBM's documented width (2 or 4 bytes), big-endian and signed, read by its bytes. */
    private static int binary(Field f, int at, int width) {
        byte[] b = f.storage().bytes;
        int v = b[f.offset() + at];
        for (int i = 1; i < width; i++) {
            v = (v << 8) | (b[f.offset() + at + i] & 0xFF);
        }
        return v;
    }

    /**
     * CEECMI -- IBM Language Environment Programming Reference, "CEECMI--Store and load message insert data":
     * {@code CALL "CEECMI" USING cond_rep insert_seq_num insert_data fc}, with cond_rep a condition token (12 bytes,
     * input and output), insert_seq_num INT4, insert_data a halfword length and up to 254 bytes, and fc FEEDBACK. IBM
     * copies the insert data and puts the address of its instance information into the token's I_S_info (bytes 9 to
     * 12), allocating one if the token has none. Here a token with I_S_info zero is given a serial number as its
     * instance id (never a z/OS address), a token holding an id this thread issued keeps it, and fc is CEE000. The
     * insert data is checked and not kept: its readers (CEEMGET, CEEMSG) are not modelled, so neither is the reuse of
     * the least recently used instance information (MSGQ). Refused by name: a token that is not case 1 (CEE000
     * included), an I_S_info this thread did not issue, a sequence number below 1, a length below 0, above 254 or past
     * the item, an argument that is not of IBM's documented width, and an omitted argument other than fc. ASSUMED from
     * the manual, never z/OS-observed (register L8).
     */
    // [rule RT-LE-MESSAGE-INSERT]
    public static void call(Field token, Field seq, Field data, Field fc) {
        if (token == null || token.length() != 12) {
            throw refuse("an omitted or short condition token");
        }
        if (seq == null || seq.length() != 4) {
            throw refuse("a sequence number that is not a fullword binary item");
        }
        if (data == null || data.length() < 2) {
            throw refuse("omitted or short insert data");
        }
        if (fc != null && fc.length() != 12) {
            throw refuse("a feedback code that is not 12 bytes");
        }
        if ((token.storage().bytes[token.offset() + 4] & 0xC0) != 0x40) {
            throw refuse("a token that is not a case-1 condition token");
        }
        int[] issued = ISSUED.get();
        int isi = binary(token, 8, 4);
        if (isi < 0 || isi > issued[0]) {
            throw refuse("an instance information id this run did not issue");
        }
        if (binary(seq, 0, 4) < 1) {
            throw refuse("an insert sequence number below 1");
        }
        int length = binary(data, 0, 2);
        if (length < 0 || length > 254) {
            throw refuse("insert data below 0 or above 254 bytes");
        }
        if (2 + length > data.length()) {
            throw refuse("insert data longer than its item");
        }
        if (isi == 0) {
            int id = ++issued[0];
            byte[] b = token.storage().bytes;
            int o = token.offset();
            for (int i = 0; i < 4; i++) {
                b[o + 8 + i] = (byte) (id >> (24 - 8 * i));
            }
        }
        if (fc != null) {
            java.util.Arrays.fill(fc.storage().bytes, fc.offset(), fc.offset() + 12, (byte) 0);
        }
    }
}
