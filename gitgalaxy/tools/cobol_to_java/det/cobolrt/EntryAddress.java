package __PACKAGE__.cobolrt;

/**
 * #11509 (register W12, ASSUMED): the value of {@code SET p TO ENTRY 'NAME'} for a PROCEDURE- / FUNCTION-POINTER the
 * program never reads (MQSACBF's callback descriptor member). The routine has no address here, so the item gets a fixed
 * non-null stand-in: not NULL, and never a handle of any block, so nothing can be read or called through it.
 */
public final class EntryAddress {
    private static final byte STAND_IN = (byte) 0xEE;

    private EntryAddress() {
    }

    public static void set(Field pointer) {
        byte[] bytes = pointer.storage().bytes;
        for (int k = 0; k < pointer.length(); k++) {
            bytes[pointer.offset() + k] = STAND_IN;
        }
    }
}
