package __PACKAGE__.cobolrt.cics;

import __PACKAGE__.cics.CicsTask;
import __PACKAGE__.cobolrt.Storage;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.function.BiConsumer;

/** One task's COMMAREA bound to a program's DFHCOMMAREA (#10910): {@link #of}, one {@link #typed} per DTO the task may
 *  carry, {@link #bind}, the body through {@link #run}, and {@link #toCaller} to hand the area back. */
public final class CommareaBinding {

    private final CicsTask task;
    private final Storage s;
    private final Charset cs;
    private final Object ca;
    private Runnable back = () -> { };
    private boolean taken;
    private boolean layouts;
    private int calen;
    private byte[] whole;  // DFHCOMMAREA's full record while the task holds only its first EIBCALEN bytes

    private CommareaBinding(CicsTask task, Storage s, Charset cs) {
        this.task = task;
        this.s = s;
        this.cs = cs;
        this.ca = task.hasCommarea() ? task.commarea(Object.class) : null;
    }

    public static CommareaBinding of(CicsTask task, Storage s, Charset cs) {
        return new CommareaBinding(task, s, cs);
    }

    /** A DTO the task may carry, `size` bytes long: `in` fills the storage from it, `out` writes it back. The first
     *  that matches wins. */
    public <T> CommareaBinding typed(Class<T> type, int size, BiConsumer<T, Storage> in, BiConsumer<T, Storage> out) {
        if (!taken && type.isInstance(ca)) {
            T dto = type.cast(ca);
            taken = true;
            in.accept(dto, s);
            back = () -> out.accept(dto, s);
            calen = DetCics.eibCalen(task, size);
        }
        return this;
    }

    /** #5053: a DTO none of typed()'s is read through its layout (for a program whose stub does not type its
     *  COMMAREA). */
    public CommareaBinding layouts() {
        layouts = true;
        return this;
    }

    /** The bytes the task carries, the LINK caller's area and an exact-length COMMAREA (X23), after typed(). */
    public CommareaBinding bind() {
        s.beyond = null;
        if (ca instanceof byte[] cb0) {  // #4501: a RETURN / XCTL with a LENGTH past the DTO
            byte[] cb = DetCics.commareaIn(cb0, cs);
            DetCics.loadCommarea(s, cb);
            calen = DetCics.eibCalen(task, cb.length);
        }
        if (layouts && calen == 0 && ca != null && !(ca instanceof byte[])) {
            byte[] cb = DetCics.layoutBytes(ca);
            DetCics.loadCommarea(s, cb);
            calen = DetCics.eibCalen(task, cb.length);
        }
        byte[] raw = task.linkArea();  // #4181: a LINK passes the caller's bytes by reference
        if (raw != null) {
            DetCics.loadCommarea(s, raw);
            if (calen == 0) {  // #11318: the caller passed another program's record (no typed() class): EIBCALEN is its length
                calen = DetCics.eibCalen(task, raw.length);
            }
            int keep = s.bytes.length;
            Runnable typed = back;
            // #7485: the bytes go to the link area BEFORE the typed write-back: it reads signed DISPLAY fields through
            // Cobol.num, which does GnuCOBOL's PUT_SIGN, so reading a field the program never touched would rewrite
            // its sign byte in the storage the caller gets back
            back = () -> {
                System.arraycopy(s.bytes, 0, raw, 0, Math.min(raw.length, keep));
                if (s.beyond != null) {
                    System.arraycopy(s.beyond, 0, raw, keep, raw.length - keep);
                }
                typed.run();
            };
        }
        // #4270 (X23): a COMMAREA the runner says is exactly EIBCALEN bytes is all DFHCOMMAREA holds for the task
        if (task.exactCommarea() && calen < s.bytes.length) {
            byte[] full = s.bytes;
            whole = full;
            s.bytes = Arrays.copyOf(full, calen);
            Runnable typed = back;
            back = () -> {
                DetCics.restoreCommarea(s, full);
                typed.run();
            };
        }
        return this;
    }

    /** EIBCALEN. */
    public int calen() {
        return calen;
    }

    /** The program's body: a reference past an exact-length COMMAREA stops it by name, and the record is whole again
     *  afterwards. */
    public void run(Runnable body) {
        try {
            body.run();
        } catch (IndexOutOfBoundsException | NullPointerException e) {
            if (whole == null) {
                throw e;
            }
            throw new DetCics.PastFrom("COMMAREA past EIBCALEN (" + calen + " bytes): not modelled");
        } finally {
            if (whole != null) {
                DetCics.restoreCommarea(s, whole);
            }
        }
    }

    /** Writes DFHCOMMAREA back to what the task carries. */
    public void toCaller() {
        back.run();
    }
}
