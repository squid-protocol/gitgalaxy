package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.DetMvs;
import __PACKAGE__.cobolrt.Field;
import __PACKAGE__.cobolrt.Funcs;
import java.nio.charset.Charset;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Locale;
import java.util.function.Supplier;

/**
 * LE condition handling -- CEEHDLR, CEEHDLU, CEESGL, CEECMI and CEEMGET (IBM z/OS Language Environment Programming Reference, "CEEHDLR
 * -- Register user-written condition handler", "CEEHDLU -- Unregister user-written condition handler", "CEESGL --
 * Signal a condition"; Programming Guide, "User-written condition handler interface"), the Java twin of the harness's
 * model tests/equivalence/le_conditions/ceecond.c (register L8). Written from IBM's manuals, ASSUMED, never z/OS-observed.
 *
 *   CALL "CEEHDLR" USING routine, token, fc      CALL "CEEHDLU" USING routine, fc      CALL "CEESGL" USING cond_rep, q_data, fc
 *   CALL "CEECMI" USING cond_rep, insert_seq_num, insert_data, fc   ({@link #cmi})
 *   CALL "CEEMGET" USING cond_token, message_area, msg_ptr, fc   ({@link #mget})
 *
 * Handlers are queued per stack frame and driven last-registered first; a frame's queue goes when the frame leaves the
 * stack. CEEHDLR gives CEE000, or CEE080 (already registered for this frame; registered again) or CEE081 (a null
 * entry). CEEHDLU gives CEE000 or CEE07S (no such registration in this frame). CEESGL drives the signalling frame's
 * handlers, then each caller's frame: result_code is preset to 20 (percolate); 10 resumes after the CEESGL, 20 goes to
 * the next handler, 21 to the first handler of the frame before. Unhandled, a CEESGL with a feedback code of severity
 * 0 to 3 gives CEE069 and resumes; severity 0 and 1 without one are ignored.
 *
 * Resume cursor (#11114): {@link #srp} (CEE3SRP) gives a token for the point after the call (COBOL: SERVICE LABEL; freed
 * with its frame); {@link #mrce} (CEEMRCE), from a handler, moves the cursor to it (CEE07V for a token CEE3SRP never gave),
 * and a handler result of 10 resumes there: {@link #resumePoint()} names it. Assumed: the cursor is per CEESGL and survives
 * percolation to a later handler. Refused by name: CEEMRCE outside a handler, a freed point, a point of an earlier frame,
 * a moved cursor no handler resumed at, CEE3SRP inside a handler or with an omitted token, more than 64 live points.
 *
 * Refused by name (UnsupportedOperationException "... is not modelled", exit 98 in the oracle): no frame source; an
 * omitted fc on a service that does not succeed; result code 60 and any other than 10 / 20 / 21 / 30 / 31 / 32; a
 * promote with no new condition token or to an IBM (PL/I) condition (IBM: invalid); more than 64 promote-and-restart
 * responses in one CEESGL; a
 * condition nested more than 10 deep (DEPTHCONDLMT default), a nested one resumed at a moved cursor; T_I_U (severity 4, or an unhandled 2 / 3 with no
 * fc); a case-1 token whose two severities differ; more than 64 registrations.
 *
 * A handler (un)registered inside a handler is modelled: the handler is an activation, so its registrations sit on its
 * own frame (live for nested conditions while it runs, gone when it returns), and a CEEHDLU there finds only those.
 *
 * A routine is a {@link Handler} (null: a null entry), a frame is any object, one per live activation, innermost first
 * ({@code frames}); an omitted fc or token is a null Field.
 *
 * The det port (#11114) reaches it through {@link #task()}: one instance per thread (run unit), whose frames are the
 * activations of the programs that call these services, each pushed by {@link #enter()} on entry and popped by
 * {@link #leave(Object)} on return (one new object per activation: ggframes.c's serial per cob_module enter). A program
 * that calls none of them pushes no frame; it can hold no registration, so a CEESGL passes its frame by as an empty one.
 * A handler is a sibling program entered with the four items as bytes ({@link #handler(Entry, boolean)}); its
 * result_code is a 4-byte binary item: BINARY (big-endian) or COMP-5 (in the order its program holds it).
 */
public final class Ceecond {
    /** A user-written condition handler: handler(c_ctok, token, result_code, new_condition). */
    public interface Handler {
        void handle(byte[] cCtok, byte[] token, int[] resultCode, byte[] newCondition);
    }

    /** A handler program's CALL entry over its four items' bytes; each array holds what the program left there. */
    public interface Entry {
        void call(byte[][] items);
    }

    private static final int MAX = 64;
    private static final int DEPTHCONDLMT = 10; // IBM-supplied default (Programming Guide, "Nested conditions")
    private static final ThreadLocal<Deque<Object>> STACK = ThreadLocal.withInitial(ArrayDeque::new);
    private static final ThreadLocal<Ceecond> TASK = ThreadLocal.withInitial(() -> new Ceecond(() -> STACK.get().toArray()));

    /** The run unit's instance (this thread's), its frames the activations {@link #enter()} pushed. */
    public static Ceecond task() {
        return TASK.get();
    }

    /** A new activation of a program that calls these services: its frame, innermost from now on. */
    public static Object enter() {
        Object frame = new Object();
        STACK.get().push(frame);
        return frame;
    }

    /** The activation `frame` returns (or is left by an exception): its frame, and with it its registrations, go. */
    public static void leave(Object frame) {
        STACK.get().removeFirstOccurrence(frame);
        if (STACK.get().isEmpty()) {
            DetMvs.dropHandles(); // the outermost activation left: what lasted as long as its frames goes
        }
    }

    /**
     * `entry` as a handler: c_ctok, token and new_condition as their bytes, result_code as a 4-byte int held in the
     * handler program's order (`bigEndian`: a BINARY item, or COMP-5 in z/OS order; else the oracle's little-endian
     * COMP-5).
     */
    public static Handler handler(Entry entry, boolean bigEndian) {
        return (cCtok, token, resultCode, newCondition) -> {
            byte[] r = new byte[4];
            put(r, resultCode[0], bigEndian);
            byte[][] items = {cCtok, token, r, newCondition};
            entry.call(items);
            resultCode[0] = get(items[2], bigEndian);
        };
    }

    private static void put(byte[] b, int v, boolean big) {
        for (int k = 0; k < 4; k++) {
            b[big ? 3 - k : k] = (byte) (v >> (8 * k));
        }
    }

    private static int get(byte[] b, boolean big) {
        int v = 0;
        for (int k = 0; k < 4; k++) {
            v |= (b[big ? 3 - k : k] & 0xFF) << (8 * k);
        }
        return v;
    }

    private static final class Reg {
        Object frame;
        Handler fn;
        byte[] token = new byte[4];
    }

    private static final class Point {
        Object frame;
        int serial;
    }

    /** The instance ids this thread has issued are 1 to the value held. */
    private static final ThreadLocal<int[]> ISSUED = ThreadLocal.withInitial(() -> new int[1]);
    private final Supplier<Object[]> frames;
    private final List<Reg> regs = new ArrayList<>();
    private final List<Point> points = new ArrayList<>();
    private int dispatching; // the handlers running now: the condition handling depth
    private int nextSerial = 1;
    private int cursor; // the resume point CEEMRCE named (0: after the CEESGL)
    private int lastResume;

    /** `frames`: the live activations, innermost (the caller of the service) first; null: no frame source, all refused. */
    public Ceecond(Supplier<Object[]> frames) {
        this.frames = frames;
    }

    private static UnsupportedOperationException refusal(String service, String what) {
        return new UnsupportedOperationException(service + ": " + what + " is not modelled");
    }

    /** A case-1 LE token (CEE000 is all zero): severity, message number, case 1 / severity / control 1, "CEE" in EBCDIC, ISI 0. */
    private static void putToken(Field fc, int sev, int msg) {
        byte[] b = fc.storage().bytes;
        int o = fc.offset();
        java.util.Arrays.fill(b, o, o + 12, (byte) 0);
        if (sev == 0 && msg == 0) {
            return;
        }
        b[o + 1] = (byte) sev;
        b[o + 2] = (byte) (msg >> 8);
        b[o + 3] = (byte) msg;
        b[o + 4] = (byte) (0x40 | (sev << 3) | 1);
        b[o + 5] = (byte) 0xC3;
        b[o + 6] = (byte) 0xC5;
        b[o + 7] = (byte) 0xC5;
    }

    private static void feedback(String service, Field fc, int sev, int msg) {
        if (fc != null) {
            putToken(fc, sev, msg);
        } else if (sev != 0 || msg != 0) {
            throw refusal(service, "signalling the service's own condition (an omitted fc)");
        }
    }

    /** The live chain; registrations of frames no longer on it are dropped (IBM: unregistered when the frame goes). */
    private Object[] live(String service) {
        if (frames == null) {
            throw refusal(service, "the caller's stack frame (no frame source for this runtime)");
        }
        Object[] chain = frames.get();
        if (chain.length < 1) {
            throw refusal(service, "a call with no stack frame");
        }
        regs.removeIf(r -> {
            for (Object f : chain) {
                if (f == r.frame) {
                    return false;
                }
            }
            return true;
        });
        points.removeIf(p -> {
            for (Object f : chain) {
                if (f == p.frame) {
                    return false;
                }
            }
            return true;
        });
        return chain;
    }

    /** The recovery point the last CEESGL resumed at: a CEE3SRP token's serial, or 0 for after the CEESGL. */
    public int resumePoint() {
        return lastResume;
    }

    // [rule RT-LE-CONDITION-HANDLING]
    public void hdlr(Handler routine, Field token, Field fc) {
        register(routine, token, 4, fc);
    }

    /** CEEHDLR whose token is a POINTER item: all its bytes reach the handler. */
    public void hdlrAddress(Handler routine, Field token, Field fc) {
        register(routine, token, token.length(), fc);
    }

    private void register(Handler routine, Field token, int width, Field fc) {
        Object[] chain = live("CEEHDLR");
        if (routine == null) {
            feedback("CEEHDLR", fc, 3, 257); // CEE081
            return;
        }
        boolean again = false;
        for (Reg r : regs) {
            again |= r.frame == chain[0] && r.fn == routine;
        }
        if (regs.size() == MAX) {
            throw refusal("CEEHDLR", "more than 64 registered handlers");
        }
        Reg r = new Reg();
        r.frame = chain[0];
        r.fn = routine;
        r.token = new byte[width];
        if (token != null) {
            System.arraycopy(token.storage().bytes, token.offset(), r.token, 0, width);
        }
        regs.add(r);
        feedback("CEEHDLR", fc, again ? 1 : 0, again ? 256 : 0); // CEE080 / CEE000
    }

    public void hdlu(Handler routine, Field fc) {
        Object[] chain = live("CEEHDLU");
        for (int i = regs.size() - 1; i >= 0; i--) {
            if (regs.get(i).frame != chain[0] || regs.get(i).fn != routine) {
                continue;
            }
            regs.remove(i);
            feedback("CEEHDLU", fc, 0, 0);
            return;
        }
        feedback("CEEHDLU", fc, 1, 252); // CEE07S
    }

    public void sgl(Field cond, Field qData, Field fc) {
        for (int i = 0; i < 4; i++) {
            if (qData.storage().bytes[qData.offset() + i] != 0) {
                throw refusal("CEESGL", "qualifying data (a q_data_token that is not zero)");
            }
        }
        sgl(cond, fc);
    }

    /**
     * A condition signalled inside a handler is a nested condition (Programming Guide, "Nested conditions"): handling
     * of the original is suspended, the most recent one is handled by the queues from the handler's frame down, and the
     * handler that signalled goes on when it is handled. Its resume cursor is kept. DEPTHCONDLMT is its IBM-supplied
     * default, 10 (the initial condition plus nine nested); one more abends, which is refused.
     */
    public void sgl(Field cond, Field fc) {
        boolean nested = dispatching > 0;
        if (dispatching >= DEPTHCONDLMT) {
            throw refusal("CEESGL", "more than 10 nested conditions (DEPTHCONDLMT, IBM default 10)");
        }
        int savedCursor = cursor;
        int savedResume = lastResume;
        try {
            signal(cond, fc, nested);
        } finally {
            if (nested) {
                cursor = savedCursor;
                lastResume = savedResume;
            }
        }
    }

    private void signal(Field cond, Field fc, boolean nested) {
        Object[] chain = live("CEESGL");
        lastResume = cursor = 0;
        if (cond == null) {
            throw refusal("CEESGL", "an omitted cond_rep");
        }
        byte[] c = new byte[12];
        System.arraycopy(cond.storage().bytes, cond.offset(), c, 0, 12);
        int sev = (c[4] >> 3) & 7;
        int kase = (c[4] & 0xFF) >> 6;
        if (kase == 1 && (((c[0] & 0xFF) << 8) | (c[1] & 0xFF)) != sev) {
            throw refusal("CEESGL", "a case-1 token whose two severities differ");
        }
        if (sev > 4) {
            throw refusal("CEESGL", "a severity above 4");
        }
        if (drive("CEESGL", chain, c, nested)) {
            feedback("CEESGL", fc, 0, 0);
            return;
        }
        sev = (c[4] >> 3) & 7; // a handler may have promoted the condition (30 / 31 / 32): it is the new one now
        if (cursor != 0) {
            throw refusal("CEESGL", "a moved resume cursor that no handler resumed at");
        }
        if (fc != null && sev <= 3) {
            putToken(fc, 0, 201); // CEE069: an unhandled condition was returned in a feedback code
            return;
        }
        if (fc == null && sev <= 1) {
            return; // a safe condition, ignored
        }
        throw refusal("CEESGL", "an unhandled condition promoted to T_I_U (thread termination)");
    }

    /**
     * The handlers, the frame `chain` names first; true when one resumed (at {@code lastResume}). A promote (30 / 31 /
     * 32, Programming Guide Table 40) replaces `c` with the handler's new_condition: 30 goes on as 20, 31 as 21, 32
     * restarts at the first handler of the same frame.
     */
    private boolean drive(String service, Object[] chain, byte[] c, boolean nested) {
        int restarts = 0;
        for (Object frame : chain) {
            boolean again;
            do {
                again = false;
                for (int i = regs.size() - 1; i >= 0; i--) {
                    if (i >= regs.size() || regs.get(i).frame != frame) { // a handler may have changed the queue (only above i)
                        continue;
                    }
                    Reg r = regs.get(i);
                    int[] result = {20}; // IBM: percolate when the handler sets no result_code
                    byte[] newCondition = new byte[12];
                    dispatching++;
                    try {
                        r.fn.handle(c.clone(), r.token.clone(), result, newCondition);
                    } finally {
                        dispatching--;
                    }
                    if (result[0] == 10) { // resume at the resume cursor: after this CEESGL, or where CEEMRCE moved it
                        if (nested && cursor != 0) {
                            throw refusal(service, "a nested condition resumed at a moved resume cursor");
                        }
                        if (cursor != 0) {
                            boolean here = false;
                            for (Point p : points) {
                                here |= p.serial == cursor && p.frame == chain[0];
                            }
                            if (!here) {
                                throw refusal(service, "resuming at a recovery point of an earlier stack frame");
                            }
                        }
                        lastResume = cursor;
                        return true;
                    }
                    if (result[0] == 21) { // the first handler of the frame before
                        break;
                    }
                    if (result[0] >= 30 && result[0] <= 32) {
                        checkPromoted(service, newCondition);
                        System.arraycopy(newCondition, 0, c, 0, 12);
                        if (result[0] == 31) {
                            break;
                        }
                        if (result[0] == 32) {
                            if (++restarts > MAX) {
                                throw refusal(service, "more than 64 promote-and-restart responses");
                            }
                            again = true;
                            break;
                        }
                        continue;
                    }
                    if (result[0] == 60) { // Table 40: only for a condition that allows it (Table 41: math, arithmetic)
                        throw refusal(service, "handler result_code 60 (fix-up and resume: no condition this model raises allows it)");
                    }
                    if (result[0] != 20) {
                        throw refusal(service, "handler result_code " + result[0] + " (only 10, 20, 21, 30, 31 and 32 are)");
                    }
                }
            } while (again);
        }
        return false;
    }

    /** A promote's new_condition: IBM calls none, or one to an IBM (PL/I) condition, invalid; refused by name. */
    private static void checkPromoted(String service, byte[] c) {
        boolean zero = true;
        for (byte b : c) {
            zero &= b == 0;
        }
        if (zero) {
            throw refusal(service, "a promote with no new condition token (IBM: invalid)");
        }
        if ((c[5] & 0xFF) == 0xC9 && (c[6] & 0xFF) == 0xC2 && (c[7] & 0xFF) == 0xD4) {
            throw refusal(service, "promoting to an IBM (PL/I) condition (IBM: invalid)");
        }
        int sev = (c[4] >> 3) & 7;
        if (((c[4] & 0xFF) >> 6) == 1 && (((c[0] & 0xFF) << 8) | (c[1] & 0xFF)) != sev) {
            throw refusal(service, "a promoted case-1 token whose two severities differ");
        }
        if (sev > 4) {
            throw refusal(service, "a promoted condition of severity above 4");
        }
    }

    /**
     * FUNCTION NUMVAL / NUMVAL-C (`currency`) on `text` in a program that registers a handler (#11114, register L8,
     * ASSUMED): an invalid argument raises a severity-3 IGZ condition. IBM's messages for it are IGZ0097S, 0151S,
     * 0152S, 0155S and 0196S (APAR PI92521); which cause gives which is not documented, so 0151 stands for all. A
     * handler must resume with CEEMRCE; an unhandled condition, and a resume into the statement, are refused.
     */
    public void numval(String text, boolean currency, Charset cs) {
        lastResume = cursor = 0;
        String s = text.toUpperCase(Locale.ROOT); // CR / DB in either case
        if ((currency ? Funcs.testNumvalC(s) : Funcs.testNumval(s)).signum() == 0) {
            return;
        }
        String service = currency ? "FUNCTION NUMVAL-C" : "FUNCTION NUMVAL";
        if (dispatching > 0) {
            throw refusal(service, "an invalid argument inside a handler");
        }
        // severity 3, message 151, case 1. The facility is in the program's record charset, so a handler's
        // `FACILITY = 'IGZ'` is true as on z/OS (register L8); CEENCOD's tokens carry it in EBCDIC
        byte[] c = {0, 3, 0, (byte) 151, 0x59, 0, 0, 0, 0, 0, 0, 0};
        System.arraycopy("IGZ".getBytes(cs), 0, c, 5, 3);
        if (!drive(service, live(service), c, false)) {
            throw refusal(service, "an unhandled invalid argument (LE ends the thread)");
        }
        if (cursor == 0) {
            throw refusal(service, "a handler resuming into the statement with the invalid argument (no CEEMRCE)");
        }
    }

    // [rule RT-LE-CONDITION-HANDLING] (the resume-cursor pair, #11114)
    /** CEE3SRP (Programming Reference, "CEE3SRP--Set resume point"): `token` (INT4, output) names the point after the call, here a serial in 4 big-endian bytes. */
    public void srp(Field token, Field fc) {
        if (dispatching > 0) {
            throw refusal("CEE3SRP", "setting a resume point inside a handler");
        }
        Object[] chain = live("CEE3SRP");
        if (token == null) {
            throw refusal("CEE3SRP", "an omitted resume_token");
        }
        if (points.size() == MAX) {
            throw refusal("CEE3SRP", "more than 64 live resume points");
        }
        Point p = new Point();
        p.frame = chain[0];
        p.serial = nextSerial++;
        points.add(p);
        byte[] b = token.storage().bytes;
        for (int k = 0; k < 4; k++) {
            b[token.offset() + k] = (byte) (p.serial >> (8 * (3 - k)));
        }
        feedback("CEE3SRP", fc, 0, 0);
    }

    /**
     * CEEMRCE (Programming Reference, "CEEMRCE--Move resume cursor explicit"): from a handler, move the resume cursor to
     * the point CEE3SRP set; the handler's result_code 10 then resumes there ({@link #resumePoint()}). A token no CEE3SRP
     * gave is CEE07V (severity 2, message 255).
     */
    public void mrce(Field token, Field fc) {
        live("CEEMRCE");
        if (dispatching == 0) {
            throw refusal("CEEMRCE", "a call outside a condition handler");
        }
        if (token == null) {
            throw refusal("CEEMRCE", "an omitted resume_token");
        }
        int serial = 0;
        for (int k = 0; k < 4; k++) {
            serial = (serial << 8) | (token.storage().bytes[token.offset() + k] & 0xFF);
        }
        for (Point p : points) {
            if (p.serial == serial) {
                cursor = serial;
                feedback("CEEMRCE", fc, 0, 0);
                return;
            }
        }
        if (serial >= 1 && serial < nextSerial) {
            throw refusal("CEEMRCE", "a resume point whose stack frame has returned (IBM: unpredictable)");
        }
        feedback("CEEMRCE", fc, 2, 255); // CEE07V
    }

    // CEECMI -- message insert data (#11114): reads no frame, so it is static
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
     * insert data is checked and not kept: its readers (CEEMGET, CEEMSG) do not read it ({@link #mget} and {@link #msg} write a stand-in), so neither is the reuse of
     * the least recently used instance information (MSGQ). Refused by name: a token that is not case 1 (CEE000
     * included), an I_S_info this thread did not issue, a sequence number below 1, a length below 0, above 254 or past
     * the item, an argument that is not of IBM's documented width, and an omitted argument other than fc. ASSUMED from
     * the manual, never z/OS-observed (register L8).
     */
    // [rule RT-LE-MESSAGE-INSERT]
    public static void cmi(Field token, Field seq, Field data, Field fc) {
        if (token == null || token.length() != 12) {
            throw refusal("CEECMI", "an omitted or short condition token");
        }
        if (seq == null || seq.length() != 4) {
            throw refusal("CEECMI", "a sequence number that is not a fullword binary item");
        }
        if (data == null || data.length() < 2) {
            throw refusal("CEECMI", "omitted or short insert data");
        }
        if (fc != null && fc.length() != 12) {
            throw refusal("CEECMI", "a feedback code that is not 12 bytes");
        }
        if ((token.storage().bytes[token.offset() + 4] & 0xC0) != 0x40) {
            throw refusal("CEECMI", "a token that is not a case-1 condition token");
        }
        int[] issued = ISSUED.get();
        int isi = binary(token, 8, 4);
        if (isi < 0 || isi > issued[0]) {
            throw refusal("CEECMI", "an instance information id this run did not issue");
        }
        if (binary(seq, 0, 4) < 1) {
            throw refusal("CEECMI", "an insert sequence number below 1");
        }
        int length = binary(data, 0, 2);
        if (length < 0 || length > 254) {
            throw refusal("CEECMI", "insert data below 0 or above 254 bytes");
        }
        if (2 + length > data.length()) {
            throw refusal("CEECMI", "insert data longer than its item");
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

    /** The EBCDIC facility ID character `b` (A to Z or 0 to 9), or 0. */
    private static char facility(int b) {
        for (int[] r : new int[][] {{0xC1, 'A', 9}, {0xD1, 'J', 9}, {0xE2, 'S', 8}, {0xF0, '0', 10}}) {
            if (b >= r[0] && b < r[0] + r[2]) {
                return (char) (r[1] + b - r[0]);
            }
        }
        return 0;
    }

    /**
     * The stand-in message of a case-1 condition token, shared by CEEMGET and CEEMSG: the facility ID, the four-digit
     * message number and the severity letter, then our own words (IBM's text is not shipped). Refuses by name, for
     * service `svc`, a token that is not case 1, whose two severities differ, above severity 4, with a message number
     * above 9999 or a facility ID that is not letters and digits.
     */
    private static StringBuilder standIn(String svc, Field token) {
        int flags = binary(token, 4, 1) & 0xFF;
        if (flags >> 6 != 1) {
            throw refusal(svc, "a token that is not a case-1 condition token");
        }
        int sev = (flags >> 3) & 7;
        if (binary(token, 0, 2) != sev) {
            throw refusal(svc, "a case-1 token whose two severities differ");
        }
        if (sev > 4) {
            throw refusal(svc, "a severity above 4");
        }
        int number = binary(token, 2, 2) & 0xFFFF;
        if (number > 9999) {
            throw refusal(svc, "a message number above 9999");
        }
        StringBuilder text = new StringBuilder();
        for (int i = 5; i < 8; i++) {
            char c = facility(binary(token, i, 1) & 0xFF);
            if (c == 0) {
                throw refusal(svc, "a facility ID that is not letters and digits");
            }
            text.append(c);
        }
        text.append(String.format(java.util.Locale.ROOT, "%04d", number)).append("IWESC".charAt(sev));
        text.append(" Stand-in: IBM message text is not modelled.");
        return text;
    }

    /**
     * CEEMSG -- IBM Language Environment Programming Reference, "CEEMSG--Get, format, and dispatch a message":
     * {@code CALL "CEEMSG" USING cond_token message_file fc}, with message_file a 4-byte binary integer (the unit
     * number of the file the message goes to; 2 is LE's default message file, SYSOUT, here standard output) and fc
     * FEEDBACK. IBM formats the message for the token and writes it to the file; here the line is the same stand-in
     * text as CEEMGET (the text differs from z/OS by construction) followed by a newline, and fc is CEE000. Refused by
     * name: the refusals of CEEMGET's token, a message_file other than 2, an argument that is not of IBM's documented
     * width and an omitted argument other than fc. ASSUMED from the manual, never z/OS-observed (register L8).
     */
    // [rule RT-LE-MESSAGE-DISPATCH]
    public static void msg(Field token, Field msgFile, Field fc) {
        if (token == null || token.length() != 12) {
            throw refusal("CEEMSG", "an omitted or short condition token");
        }
        if (msgFile == null || msgFile.length() != 4) {
            throw refusal("CEEMSG", "a message_file that is not a fullword binary item");
        }
        if (fc != null && fc.length() != 12) {
            throw refusal("CEEMSG", "a feedback code that is not 12 bytes");
        }
        StringBuilder text = standIn("CEEMSG", token);
        if (binary(msgFile, 0, 4) != 2) {
            throw refusal("CEEMSG", "a message_file other than 2 (the default message file)");
        }
        System.out.print(text + "\n");
        System.out.flush();
        if (fc != null) {
            java.util.Arrays.fill(fc.storage().bytes, fc.offset(), fc.offset() + 12, (byte) 0);
        }
    }

    /**
     * CEEMGET -- IBM Language Environment Programming Reference, "CEEMGET--Get a message":
     * {@code CALL "CEEMGET" USING cond_token message_area msg_ptr fc}, with cond_token a 12-byte condition token,
     * message_area 80 characters (the message left-justified, blank-padded), msg_ptr a 4-byte binary integer passed as
     * zero on the first call and returned as zero once the whole message is out, and fc FEEDBACK. IBM's message text is
     * not shipped: the message written is a stand-in, the facility ID, four-digit message number and severity letter
     * (I, W, E, S, C) of the token followed by our own words, so it differs from z/OS by construction. It always fits,
     * so fc is CEE000. Refused by name: a token that is not case 1 (CEE000 included), whose two severities differ, with
     * a severity above 4, a message number above 9999 or a facility ID that is not letters and digits; a msg_ptr that
     * is not zero; an argument that is not of IBM's documented width; an omitted argument other than fc. ASSUMED from
     * the manual, never z/OS-observed (register L8).
     */
    // [rule RT-LE-MESSAGE-GET]
    public static void mget(Field token, Field area, Field msgPtr, Field fc, Charset cs) {
        if (token == null || token.length() != 12) {
            throw refusal("CEEMGET", "an omitted or short condition token");
        }
        if (area == null || area.length() != 80) {
            throw refusal("CEEMGET", "a message area that is not 80 characters");
        }
        if (msgPtr == null || msgPtr.length() != 4) {
            throw refusal("CEEMGET", "a msg_ptr that is not a fullword binary item");
        }
        if (fc != null && fc.length() != 12) {
            throw refusal("CEEMGET", "a feedback code that is not 12 bytes");
        }
        StringBuilder text = standIn("CEEMGET", token);
        if (binary(msgPtr, 0, 4) != 0) {
            throw refusal("CEEMGET", "a msg_ptr that is not zero (a later segment of a message)");
        }
        byte[] written = text.toString().getBytes(cs);
        byte blank = " ".getBytes(cs)[0];
        for (int i = 0; i < 80; i++) {
            area.storage().bytes[area.offset() + i] = i < written.length ? written[i] : blank;
        }
        if (fc != null) {
            java.util.Arrays.fill(fc.storage().bytes, fc.offset(), fc.offset() + 12, (byte) 0);
        }
    }
}
